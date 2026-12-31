"""
Python module to render web interface.

Coding Assistance: Claude
Coding Review: Emily 2026/12/31
"""

from flask import Flask, render_template

app = Flask(__name__)

@app.route("/")          # the home page address
def library():
    return render_template("index.html")   # looks in templates/

if __name__ == "__main__":
    app.run(debug=True)  # restarts when Python files change