"""A browser dashboard that controls the light over Web Bluetooth.

The page runs fairyctl itself in the browser with Pyodide (bridge.py is its entry
point) and writes the packets with Web Bluetooth, so no server talks to the light.
server.py builds the static site and serves it on localhost for the laptop.
"""
