FROM python:3.11-slim
WORKDIR /app
COPY requirements-runtime.txt .
RUN --mount=type=secret,id=pip_ca if [ -f /run/secrets/pip_ca ]; then export PIP_CERT=/run/secrets/pip_ca; fi && pip install --no-cache-dir -r requirements-runtime.txt
COPY lineguard lineguard
COPY dashboard dashboard
COPY configs configs
COPY .streamlit .streamlit
CMD ["python", "-m", "uvicorn", "lineguard.service:app", "--host", "0.0.0.0", "--port", "8765"]
