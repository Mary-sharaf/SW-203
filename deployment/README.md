# Deployment

## Run locally

1. Install Python 3.8 or newer.
2. From the repository root, install the dependencies:

   ```
   pip install -r requirements.txt
   ```

3. (Optional) Set a session key. Without it, a random key is generated on each start:

   ```
   set SECRET_KEY=<any long random string>      (Windows cmd)
   $env:SECRET_KEY="<any long random string>"   (PowerShell)
   ```

4. Start the application:

   ```
   python src/app.py
   ```

5. Open http://127.0.0.1:5000 in a browser.

## Run the tests

```
python -m pytest
```

Docker and CI/CD files will be added in Phase 5.
