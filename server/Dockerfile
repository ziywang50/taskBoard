# Use an official Python image as base
FROM python:3.12

# Set the working directory inside the container
WORKDIR /app

# Copy the requirements file and install dependencies
COPY requirements.txt .

# Install MySQL client
RUN pip install --no-cache-dir -r requirements.txt

# No need to copy files as we'll mount them as a volume

# Expose the port that fastAPI runs on
EXPOSE 8001

# Set the default command to run fastAPI
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001", "--reload"]
