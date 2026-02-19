# PDF Upload Debug Guide

## 🔍 Step-by-Step Debugging

### Step 1: Open Browser Console
1. Open your browser to `http://localhost:8005`
2. Press **F12** to open Developer Tools
3. Click the **Console** tab

### Step 2: Check for Errors
Look for any **red error messages** in the console. Common errors:
- `confetti is not defined`
- `fetch is not a function`
- `Cannot read property of undefined`

### Step 3: Test Upload Function Manually
In the console, paste this and press Enter:

```javascript
// Test if uploadPDF function exists
console.log(typeof uploadPDF);
```

**Expected**: Should print `"function"`
**If "undefined"**: JavaScript file didn't load properly

### Step 4: Test File Selection
1. Click "Choose File" and select a PDF
2. In console, paste:

```javascript
// Check if file is selected
const file = document.getElementById('pdfFile').files[0];
console.log('File selected:', file ? file.name : 'NO FILE');
```

**Expected**: Should show your PDF filename

### Step 5: Test Upload Endpoint
In console, paste this to test if server is responding:

```javascript
fetch('/upload', {
    method: 'POST',
    headers: { 
        'Authorization': 'Bearer ' + document.cookie.split('access_token=')[1]?.split(';')[0]
    }
}).then(r => console.log('Server response:', r.status))
  .catch(e => console.error('Network error:', e));
```

**Expected**: Should show status code (400 or 401 is OK, means server is responding)
**If error**: Server is not running or CORS issue

### Step 6: Check Network Tab
1. Click **Network** tab in DevTools
2. Click "Upload & Process" button
3. Look for `/upload` request
   - **If no request appears**: JavaScript is broken
   - **If request shows red/failed**: Check the response

### Step 7: Manual Upload Test
Try this complete upload test in console:

```javascript
async function testUpload() {
    const fileInput = document.getElementById('pdfFile');
    if (!fileInput.files[0]) {
        console.error('No file selected!');
        return;
    }
    
    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    
    const token = document.cookie.split('access_token=')[1]?.split(';')[0];
    console.log('Token:', token ? 'Found' : 'MISSING');
    
    try {
        const res = await fetch('/upload', {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` },
            body: formData
        });
        
        console.log('Status:', res.status);
        const data = await res.json();
        console.log('Response:', data);
    } catch (err) {
        console.error('Error:', err);
    }
}

testUpload();
```

## 📋 What to Report

After running these tests, tell me:
1. **Any red errors** from Step 2
2. **Result of Step 3** (function or undefined?)
3. **Result of Step 5** (status code or error?)
4. **Result of Step 7** (full console output)

## 🚨 Quick Fixes

### If "confetti is not defined"
The CDN might be blocked. Comment out line 411-415 in dashboard.html

### If "Token: MISSING"
You're not logged in. Go to `/` and login with Google first

### If "CORS error"
Server needs CORS headers. Add to main.py:
```python
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(CORSMiddleware, allow_origins=["*"])
```

### If button does nothing at all
Check if onclick is working:
```javascript
document.querySelector('.btn-upload').onclick = function() { 
    console.log('Button clicked!'); 
    uploadPDF(); 
};
```
