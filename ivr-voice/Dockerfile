FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p audio_files test_audio temp_audio

EXPOSE 8000

CMD ["python", "main.py"]