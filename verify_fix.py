import os
import requests
from jose import jwt
from datetime import datetime, timedelta
from reportlab.pdfgen import canvas
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 30))

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def create_dummy_pdf(filename="test.pdf"):
    c = canvas.Canvas(filename)
    c.drawString(100, 750, "Hello World! This is a test PDF for verification.")
    c.save()
    print(f"Created {filename}")

def test_upload():
    # 1. Create PDF
    create_dummy_pdf()
    
    # 2. Create Token
    token = create_access_token({"sub": "test@example.com"})
    print(f"Generated token for test user.")
    
    # 3. Upload
    url = "http://localhost:8005/upload"
    files = {'file': open('test.pdf', 'rb')}
    cookies = {'access_token': token}
    
    print(f"Uploading to {url}...")
    try:
        response = requests.post(url, files=files, cookies=cookies)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.text}")
        
        if response.status_code == 200:
            print("SUCCESS: Upload verified!")
        else:
            print("FAILURE: Upload failed.")
    except Exception as e:
        print(f"Request failed: {e}")

if __name__ == "__main__":
    test_upload()
