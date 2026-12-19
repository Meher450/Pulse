FROM python:3.9-slim

# Set working directory
WORKDIR /app

# Install dependencies
COPY requirements.txt .

#RUN pip install --upgrade pip
RUN pip install --no-cache-dir --progress-bar=off -r requirements.txt

# Copy project files
COPY . .

# Expose the application port
EXPOSE 8000

# Use gunicorn with some reasonable defaults
CMD ["gunicorn", "--config", "gunicorn.conf.py", "main:app"]
