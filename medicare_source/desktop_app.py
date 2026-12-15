"""MediCare as a desktop program.

Starts the server inside this process and shows it in its OWN window (Edge or Chrome in "app"
mode: no tabs, no address bar). When you close the window, the program stops.
Started by desktop.pyw (double-click, no black console window)."""
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import db  # noqa: E402  (loads the .env settings file)


# ---------- small helpers ----------
def show(kind, message):
    """Show a message box (kind: 'error' or 'info'); falls back to stderr if Tkinter is missing."""
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        (messagebox.showerror if kind == "error" else messagebox.showinfo)("MediCare", message, parent=root)
        root.destroy()
    except Exception:
        print(message, file=sys.stderr)


def ask_password():
    """Ask for the MySQL password once. Returns None if the person cancels."""
    try:
        import tkinter
        from tkinter import simpledialog
        root = tkinter.Tk()
        root.withdraw()
        answer = simpledialog.askstring(
            "MediCare", "Enter your MySQL password (user: root).\nIt is saved only on this computer.",
            show="*", parent=root)
        root.destroy()
        return answer
    except Exception:
        return None


def find_browser():
    """Edge or Chrome (both support the borderless 'app' window). MEDICARE_BROWSER overrides."""
    if os.getenv("MEDICARE_BROWSER"):
        return os.getenv("MEDICARE_BROWSER")
    roots = [os.getenv("ProgramFiles", r"C:\Program Files"),
             os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.getenv("LOCALAPPDATA", "")]
    relative = [os.path.join("Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join("Google", "Chrome", "Application", "chrome.exe")]
    for rel in relative:
        for root in roots:
            path = os.path.join(root, rel) if root else ""
            if path and os.path.exists(path):
                return path
    for name in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    return None


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_until_up(port, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            return True
        except OSError:
            time.sleep(0.1)
    return False


# ---------- start-up ----------
def build_app():
    """Create the Flask app (this also creates the database). Asks for the MySQL password if needed."""
    from app import create_app
    try:
        import pymysql
        mysql_error = pymysql.err.OperationalError
    except ImportError:  # only when running without MySQL (tests)
        mysql_error = ()  # an empty tuple catches nothing
    for _ in range(3):
        try:
            return create_app()
        except mysql_error as e:
            code = e.args[0] if e.args else 0
            if code == 1045:  # access denied: wrong or missing password
                password = ask_password()
                if password is None:
                    sys.exit(0)
                db.save_setting("DB_PASSWORD", password)
            else:
                show("error", "Cannot connect to MySQL.\n\nStart the MySQL service first:\n"
                              "Win + R, type services.msc, find MySQL80, right click, Start.\n\n"
                              f"Details: {e}")
                sys.exit(1)
    show("error", "The MySQL password was not accepted three times.")
    sys.exit(1)


def run():
    if not os.getenv("SECRET_KEY"):
        db.save_setting("SECRET_KEY", secrets.token_hex(32))  # keeps logins safe, created once
    app = build_app()

    from werkzeug.serving import make_server
    port = free_port()
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if not wait_until_up(port):
        show("error", "The program could not start its server.")
        sys.exit(1)

    url = f"http://127.0.0.1:{port}/"
    browser = find_browser()
    if browser:
        profile = os.path.join(HERE, ".window-profile")  # own profile, so we can wait for the window
        subprocess.Popen([browser, f"--app={url}", f"--user-data-dir={profile}",
                          "--window-size=1366,860", "--no-first-run",
                          "--no-default-browser-check"]).wait()
    else:  # no Edge/Chrome found: open the normal browser instead
        webbrowser.open(url)
        show("info", "MediCare is running in your browser.\nClose this message to stop the program.")
    server.shutdown()
    server.server_close()


def main():
    try:
        run()
    except SystemExit:
        raise
    except Exception:
        details = traceback.format_exc()
        with open(os.path.join(HERE, "desktop-error.log"), "w", encoding="utf-8") as f:
            f.write(details)
        show("error", "MediCare could not start.\n\n" + details.strip().splitlines()[-1] +
             "\n\nMore details: desktop-error.log")
        sys.exit(1)


if __name__ == "__main__":
    main()
