FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install OS dependencies required by FAISS and pandas
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt

# Copy codebase
COPY . .

# Ensure upload and dynamic frontend directories exist securely
RUN mkdir -p uploads
RUN mkdir -p frontend/graphs

# Expose the API port
EXPOSE 8000

# Start the FastAPI Uvicorn Server
# Binding to 0.0.0.0 is crucial for Docker networking routing to the host machine
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
