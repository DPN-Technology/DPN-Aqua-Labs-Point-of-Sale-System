"""v2.11.3 final Store Network routing hardening."""
from __future__ import annotations
from PySide6.QtCore import QTimer
from .modern_ui_v2108 import network_center_v2108, v2108_refresh_command_center

def page_v2113(self,name):
    if name=="Store Network":
        return network_center_v2108(self)
    return self._v2113_old_page(name)

def refresh_v2113(self,*a,**kw):
    result=self._v2113_old_refresh(*a,**kw)
    if getattr(self,"current_page","")=="Store Network" and hasattr(self,"v2108_terminals"):
        v2108_refresh_command_center(self)
    return result

def apply_modern_ui_v2113(Main):
    Main._v2113_old_page=Main.page
    Main.page=page_v2113
    Main._v2113_old_refresh=Main.refresh
    Main.refresh=refresh_v2113
    old_init=Main.__init__
    def init(self,*a,**kw):
        old_init(self,*a,**kw)
        QTimer.singleShot(0,lambda:v2108_refresh_command_center(self) if hasattr(self,"v2108_terminals") else None)
    Main.__init__=init
