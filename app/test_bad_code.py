import subprocess
import os

def insecure_function():
    target = "8.8.8.8"
    # Bandit should catch this module usage (B404/B602)
    subprocess.Popen("ping -c 1 " + target, shell=True)
    
    # Flake8 should catch this unused variable
    unused_var = "this is unused"
    
def hardcoded_secrets():
    # Bandit should catch this hardcoded password (B105)
    password = "super_secret_password_123!"
    return password
