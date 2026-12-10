"""Where everything is in a stacked Gridfinity drawer, and what to lift to get it.

`inventory.layout` holds the drawer rules and the file's structure; the web app
(`inventory.api`) and the command line (`inventory.cli`) are built on top of it.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("inventory-system")
except PackageNotFoundError:  # running from a source checkout without install
    __version__ = "0.0.0+unknown"
