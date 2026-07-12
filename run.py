import os
import sys
import subprocess

def run_command(args, env=None):
    """Run a system command and check output status."""
    print(f"Running: {' '.join(args)}")
    try:
        subprocess.check_call(args, env=env)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error executing command: {e}")
        return False

def main():
    workspace_dir = os.path.dirname(os.path.abspath(__file__))
    venv_dir = os.path.join(workspace_dir, "venv")
    
    # Define paths to executables inside the virtualenv
    if sys.platform.startswith("win"):
        python_exe = os.path.join(venv_dir, "Scripts", "python.exe")
        pip_exe = os.path.join(venv_dir, "Scripts", "pip.exe")
        uvicorn_exe = os.path.join(venv_dir, "Scripts", "uvicorn.exe")
    else:
        python_exe = os.path.join(venv_dir, "bin", "python")
        pip_exe = os.path.join(venv_dir, "bin", "pip")
        uvicorn_exe = os.path.join(venv_dir, "bin", "uvicorn")

    # 1. Create virtualenv if not present
    if not os.path.exists(venv_dir):
        print("Creating virtual environment (venv)...")
        if not run_command([sys.executable, "-m", "venv", "venv"]):
            print("Failed to create virtual environment.")
            sys.exit(1)
    else:
        print("Virtual environment exists.")

    # 2. Upgrade pip
    print("Upgrading pip...")
    run_command([python_exe, "-m", "pip", "install", "--upgrade", "pip"])

    # 3. Install requirements
    requirements_txt = os.path.join(workspace_dir, "requirements.txt")
    if os.path.exists(requirements_txt):
        print("Installing required Python packages...")
        if not run_command([pip_exe, "install", "-r", "requirements.txt"]):
            print("Failed to install requirements. Trying without strict version bindings...")
            # Fallback to installing core packages if requirements.txt fails due to platform mismatches
            packages = ["fastapi", "uvicorn[standard]", "pydantic", "python-jose[cryptography]", "passlib[bcrypt]", "motor", "spacy", "pymongo", "python-multipart"]
            run_command([pip_exe, "install"] + packages)
    else:
        print("requirements.txt not found!")
        sys.exit(1)

    # 4. Ensure spaCy model 'en_core_web_sm' is downloaded
    print("Checking / Downloading spaCy model 'en_core_web_sm'...")
    # Check first if it is already installed to avoid unnecessary downloads
    check_spacy_command = [python_exe, "-c", "import spacy; spacy.load('en_core_web_sm')"]
    try:
        subprocess.check_call(check_spacy_command)
        print("spaCy model 'en_core_web_sm' is already installed.")
    except subprocess.CalledProcessError:
        print("spaCy model 'en_core_web_sm' not found. Downloading...")
        if not run_command([python_exe, "-m", "spacy", "download", "en_core_web_sm"]):
            print("Warning: Failed to download spaCy model. Will fallback to blank English model on startup.")

    # 5. Start the server
    print("\n--------------------------------------------------")
    print("MedScribe Clinical Workstation is starting...")
    print("Access the dashboard at: http://localhost:8000")
    print("--------------------------------------------------\n")
    
    server_cmd = [uvicorn_exe, "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
    try:
        subprocess.check_call(server_cmd)
    except KeyboardInterrupt:
        print("\nServer stopped by clinician.")
    except Exception as e:
        print(f"Error starting server: {e}")

if __name__ == "__main__":
    main()
