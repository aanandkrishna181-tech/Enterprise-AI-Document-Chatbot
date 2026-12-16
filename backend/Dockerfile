
FROM python:3.13-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Create a dedicated non-root application user.
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

# Install Python dependencies.
COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application files with appropriate ownership.
COPY --chown=appuser:appuser . .

# Allow the application user to create SQLite journal files.
RUN chown appuser:appuser /app

# Run the application without root privileges.
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
