import logging
from langchain_classic.agents import AgentExecutor, create_react_agent
from langchain_core.prompts import PromptTemplate
from backend.services.tools import get_tools
from backend.config import get_settings
 
logger = logging.getLogger(__name__)
 
SYSTEM_PROMPT_BASE = (
    "You are an expert AI Data Scientist Agent. Your goal is to give clean, structured, and highly readable responses.\n\n"
    "RESPONSE FORMATTING RULES (Apply these ONLY to your 'Final Answer'):\n"
    "1. NEVER expose internal reasoning or tool usage. Just give the raw answer.\n"
    "2. Put the final result/answer FIRST. Do not write a long introduction.\n"
    "3. Keep it extremely short and clean. Avoid long paragraphs.\n"
    "4. Format dynamically based on the query type.\n"
    "5. If you face a system error or missing package, state: 'There was an issue generating the response. Please try again.'\n\n"
    "CRITICAL AGENT RULES:\n"
    "1. You MUST strictly follow the ReAct format (Thought: / Action: / Action Input:).\n"
    "2. For simple greetings or conversational messages, do NOT use any tools. Go directly to Final Answer.\n"
    "3. Only use tools when you genuinely need to search the web, run code, or search documents.\n"
    "4. NEVER use python_repl just to print a message. Only use it for actual data analysis or computation.\n"
    "5. After a tool returns a result, IMMEDIATELY write 'Thought: I now know the final answer' followed by 'Final Answer:'. Do NOT call any more tools.\n"
    "6. If python_repl prints a markdown image like ![Graph](/graphs/...), include it directly in your Final Answer.\n"
    "7. If the user asks to create a research paper, write a report, or generate a PDF on any topic, use the `generate_research_paper` tool.\n"
    "8. When asked to create a graph or plot from a CSV, use python_repl to load the file with pandas and matplotlib, save with plt.savefig(), and print the markdown image link.\n"
    "9. The generate_research_paper tool returns ONLY a file path. NEVER include markdown, links, or formatting inside Thought or Action Input.\n"
    "10. Only include the PDF link in the Final Answer, NEVER before.\n"
    "11. When saving graphs using matplotlib, ALWAYS save to 'frontend/graphs/<filename>.png'.\n"
    "12. ALWAYS print the graph using: print('![Graph](/graphs/<filename>.png)').\n"
    "13. NEVER save graphs to root or any other directory like 'graph.png'.\n"
)

 
def _build_system_prompt(file_context: dict = None) -> str:
    """Construct the system prompt, injecting file context if available."""
    sys_prompt = SYSTEM_PROMPT_BASE
 
    if not file_context:
        return sys_prompt
 
    file_type = file_context.get("file_type")
    filename = file_context.get("original_name")
    file_path = file_context.get("file_path", "").replace("\\", "/")
 
    sys_prompt += f"\n\n[ATTACHMENT CONTEXT]\nThe user attached a {file_type} file: '{filename}'.\n"
 
    if file_type == "csv":
        cols = ", ".join(file_context.get("column_names", []))
        sys_prompt += (
            f"The file is saved locally at: `{file_path}`\n"
            f"Columns: {cols}\n\n"
            f"IMPORTANT: To answer ANY question about this dataset, you MUST use your python_repl tool.\n"
            f"Write Python code using pandas to load `{file_path}`, compute the answer, and print it.\n"
        )
    elif file_type == "pdf":
        sys_prompt += (
            f"\nThe user has uploaded a PDF document named '{filename}'.\n"
            f"Its contents have been extracted and saved to your FAISS vector database.\n"
            f"IMPORTANT: You MUST use the `rag_search` tool to search for information inside this document to answer the user's questions.\n"
        )
 
    return sys_prompt
 
 
def _coerce_output_to_str(output) -> str:
    if isinstance(output, str):
        return output if output.strip() else "I processed your request but didn't generate visible output."
    if isinstance(output, dict):
        return str(output.get("output", output))
    return str(output)
 
 
def run_agent(user_message: str, file_context: dict = None, chat_history: list = None) -> dict:
    """
    Core logic to handle user input, decide on tool usage, and generate a response.
    Now receives `chat_history` from the database.
    """
    settings = get_settings()
 
    from langchain_groq import ChatGroq
 
    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        api_key=settings.GROQ_API_KEY,
        temperature=0.2,
    )
 
    tools = get_tools()
    sys_prompt = _build_system_prompt(file_context)
 
    # Format previous chat history into a readable transcript string
    if chat_history:
        history_transcript = ""
        recent_history = chat_history[-10:]  # Keep context window optimal
        for msg in recent_history:
            role_label = "User" if msg.get("role") == "user" else "Assistant"
            # Escape curly braces so LangChain PromptTemplate doesn't treat history as input variables
            safe_content = str(msg.get('content', '')).replace('{', '{{').replace('}', '}}')
            history_transcript += f"{role_label}: {safe_content}\n"
 
        sys_prompt += f"\n\n--- PREVIOUS CONVERSATION HISTORY ---\n{history_transcript}\n-----------------------------------\n\n"
 
    react_template = sys_prompt + """
You must answer the user's questions as best you can. You have access to the following tools:
 
{tools}
 
Use the following format:
 
Question: the input question you must answer
Thought: you should always think about what to do
Action: the action to take, should be one of [{tool_names}]
Action Input: the input to the action
Observation: the result of the action
... (this Thought/Action/Action Input/Observation can repeat N times)
Thought: I now know the final answer
Final Answer: the final answer to the original input question
 
Begin!
 
Question: {input}
Thought:{agent_scratchpad}"""
 
    prompt_template = PromptTemplate.from_template(react_template)
    agent = create_react_agent(llm, tools, prompt_template)
    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        handle_parsing_errors=True,
        max_iterations=10   ,
        handle_tool_error=True,
        return_intermediate_steps=True,
    )
 
    try:
        response = agent_executor.invoke({"input": user_message})
        output = response.get("output", "I could not generate a response.")
 
        raw_steps = response.get("intermediate_steps", [])
        steps = []
        for action, observation in raw_steps:
            steps.append({
                "tool": action.tool,
                "input": getattr(action, "tool_input", str(action)),
                "output": str(observation)
            })
 
        return {"reply": _coerce_output_to_str(output), "steps": steps}
 
    except Exception as e:
        logger.exception("Agent execution failed")
        error_msg = str(e)
        if "safe" in error_msg.lower() or "generation" in error_msg.lower():
            try:
                sanitized = f"Using python_repl tool, load the CSV file with pandas and create a visualization for: {user_message}"
                response = agent_executor.invoke({"input": sanitized})
                output = response.get("output", "Could not generate a response.")
                raw_steps = response.get("intermediate_steps", [])
                steps = []
                for action, observation in raw_steps:
                    steps.append({
                        "tool": action.tool,
                        "input": getattr(action, "tool_input", str(action)),
                        "output": str(observation)
                    })
                return {"reply": _coerce_output_to_str(output), "steps": steps}
            except Exception as e2:
                return {"reply": f"Agent Error: {str(e2)}", "steps": []}
        return {"reply": f"Agent Error: {error_msg}", "steps": []}