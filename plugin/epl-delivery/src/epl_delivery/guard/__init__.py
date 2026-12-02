"""Guard checks shared by the plugin's hooks and its servers (R1).

Standard library only, and importable on Python 3.9: the hooks run these checks with the system
`python3`, without the project's virtual environment, so they still hold on a fresh machine.
Every check a hook performs is also enforced inside the server it protects (D20).
"""
