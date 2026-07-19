## First time setup 

### (1) Setup venv, pip install all requirements

### (2) Go to the frontend folder and run the npm install


## How to run  :

### (1) Start the Backend 

cd to the backend folder, then :

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000  
```

### (2) Start the Investment Research Council (If you use local LLM from ollama, make sure it is running)

cd to the riskAdvisor folder, then :
```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000  
```

### (3) Start the Frontend

cd to the frontend folder, then :
```powershell
npm run dev
```

