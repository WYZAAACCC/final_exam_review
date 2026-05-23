#!/usr/bin/env python3
"""Final Exam Review System - unified launcher"""
import os
import sys
import time
import signal
import socket
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
BACKEND_PORT = 8000
FRONTEND_PORT = 3000

processes: list[tuple[str, subprocess.Popen]] = []


def is_port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            s.connect((host, port))
            return True
    except Exception:
        return False


def wait_for_port(port: int, timeout: float = 15.0) -> bool:
    """Poll until port is open or timeout expires."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_port_open(port):
            return True
        time.sleep(0.5)
    return False


def print_banner():
    print("=" * 56)
    print("  Final Exam Review System")
    print("=" * 56)
    print()


def print_ok(service: str, port: int, extra: str = ""):
    print(f"  [OK] {service}  http://localhost:{port}")
    if extra:
        print(f"       {extra}")


def print_start(service: str, port: int):
    print(f"  [..] Starting {service} (port {port})...")


def print_fail(service: str, port: int, reason: str = ""):
    print(f"  [FAIL] {service} (port {port})")
    if reason:
        print(f"         {reason}")


def start_backend():
    if is_port_open(BACKEND_PORT):
        print_ok("Backend", BACKEND_PORT)
        print(f"       API docs: http://localhost:{BACKEND_PORT}/docs")
        return True

    print_start("Backend", BACKEND_PORT)

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"

    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", "0.0.0.0", "--port", str(BACKEND_PORT)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        processes.append(("Backend", proc))

        if wait_for_port(BACKEND_PORT, timeout=20):
            print_ok("Backend", BACKEND_PORT)
            print(f"       API docs: http://localhost:{BACKEND_PORT}/docs")
            return proc
        else:
            # Read stderr for diagnosis
            stderr_output = ""
            try:
                proc.stdout.close()
                stderr_output = proc.stderr.read().decode("utf-8", errors="replace")
                proc.stderr.close()
            except Exception:
                pass
            if proc.poll() is not None:
                print_fail("Backend", BACKEND_PORT, f"Exit code: {proc.returncode}")
                if stderr_output:
                    for line in stderr_output.strip().split("\n")[-5:]:
                        print(f"         {line.strip()}")
            else:
                proc.terminate()
                print_fail("Backend", BACKEND_PORT, "Timed out waiting for port")
            return None
    except Exception as e:
        print_fail("Backend", BACKEND_PORT, str(e))
        return None


def start_frontend():
    if is_port_open(FRONTEND_PORT):
        print_ok("Frontend", FRONTEND_PORT)
        return True

    if not (FRONTEND_DIR / "node_modules").exists():
        print_fail("Frontend", FRONTEND_PORT, "node_modules not found. Run: cd frontend && npm install")
        return None

    print_start("Frontend", FRONTEND_PORT)

    env = os.environ.copy()
    vite_cmd = FRONTEND_DIR / "node_modules" / ".bin" / "vite.cmd"
    vite_bin = FRONTEND_DIR / "node_modules" / ".bin" / "vite"

    if sys.platform == "win32" and vite_cmd.exists():
        cmd = [str(vite_cmd), "--host", "0.0.0.0", "--port", str(FRONTEND_PORT)]
    elif vite_bin.exists():
        cmd = [str(vite_bin), "--host", "0.0.0.0", "--port", str(FRONTEND_PORT)]
    else:
        cmd = ["npx", "vite", "--host", "0.0.0.0", "--port", str(FRONTEND_PORT)]

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(FRONTEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        processes.append(("Frontend", proc))

        if wait_for_port(FRONTEND_PORT, timeout=15):
            print_ok("Frontend", FRONTEND_PORT)
            return proc
        else:
            if proc.poll() is not None:
                stderr_output = ""
                try:
                    proc.stdout.close()
                    stderr_output = proc.stderr.read().decode("utf-8", errors="replace")
                    proc.stderr.close()
                except Exception:
                    pass
                print_fail("Frontend", FRONTEND_PORT, f"Exit code: {proc.returncode}")
                if stderr_output:
                    for line in stderr_output.strip().split("\n")[-5:]:
                        print(f"         {line.strip()}")
            else:
                proc.terminate()
                print_fail("Frontend", FRONTEND_PORT, "Timed out waiting for port")
            return None
    except Exception as e:
        print_fail("Frontend", FRONTEND_PORT, str(e))
        return None


def cleanup(*args):
    print("\n\n  Shutting down...")
    for name, proc in processes:
        if proc and proc.poll() is None:
            print(f"  -> Stopping {name}")
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    processes.clear()
    print("  Done.\n")
    sys.exit(0)


def main():
    print_banner()

    # Register signal handlers (SIGTERM not available on Windows)
    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    # Check .env at project root
    env_file = ROOT / ".env"
    if not env_file.exists():
        example = ROOT / ".env.example"
        if example.exists():
            env_file.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
            print("  [!] Created .env from .env.example — edit with your API key.")
        else:
            print("  [!] No .env found. Create one with DEEPSEEK_API_KEY=your_key")
    print()

    be = start_backend()
    print()
    fe = start_frontend()

    print()
    print("=" * 56)
    be_ok = be is True or (be is not None and be.poll() is None)
    fe_ok = fe is True or (fe is not None and fe.poll() is None)

    if be_ok and fe_ok:
        print("  All services started!")
        print(f"  Frontend: http://localhost:{FRONTEND_PORT}")
        print(f"  Backend:  http://localhost:{BACKEND_PORT}")
        print(f"  API docs: http://localhost:{BACKEND_PORT}/docs")
        print(f"  Default login: admin / admin123")
        print()
        print("  Press Ctrl+C to stop")
    elif be_ok:
        print("  Backend running, frontend not started.")
        print(f"  Try: cd frontend && npx vite --port {FRONTEND_PORT}")
    elif fe_ok:
        print("  Frontend running, backend not started.")
        print(f"  Try: cd backend && uvicorn app.main:app --port {BACKEND_PORT}")
    else:
        print("  Both failed. Check error messages above.")
    print("=" * 56)

    try:
        while True:
            time.sleep(1)
            for name, proc in list(processes):
                if proc and proc.poll() is not None:
                    print(f"\n  [!] {name} exited (code={proc.returncode})")
                    processes.remove((name, proc))
                    if not processes:
                        return
    except KeyboardInterrupt:
        pass
    finally:
        cleanup()


if __name__ == "__main__":
    main()
