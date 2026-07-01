#!/usr/bin/env python3
"""PPT Master - SVG to PPTX Tool (thin wrapper).

Delegates to the svg_to_pptx package. Kept for CLI backward compatibility:
    python3 scripts/svg_to_pptx.py <project_path> -s final
"""

from server.ppt_engine.console_encoding import configure_utf8_stdio
from server.ppt_engine.svg_to_pptx import main

configure_utf8_stdio()

if __name__ == '__main__':
    main()
