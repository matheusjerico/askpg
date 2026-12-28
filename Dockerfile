FROM python:3.13-slim
WORKDIR /app
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt
COPY askpg askpg
COPY docs_mcp docs_mcp
RUN useradd --no-create-home app
USER app
ENV HOST=0.0.0.0 PYTHONUNBUFFERED=1
CMD ["python", "-m", "docs_mcp.server"]
