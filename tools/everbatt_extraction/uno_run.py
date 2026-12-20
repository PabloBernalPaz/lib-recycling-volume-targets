"""Minimal LibreOffice UNO bridge to set inputs, recalculate and read cells of the EverBatt workbook.
Start LibreOffice first with: soffice --headless --accept="socket,host=localhost,port=2002;urp;"
"""
import uno, sys, json, time, subprocess, os
from com.sun.star.beans import PropertyValue
def pv(n,v):
    p=PropertyValue(); p.Name=n; p.Value=v; return p
def connect():
    local=uno.getComponentContext()
    res=local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver",local)
    for i in range(60):
        try:
            return res.resolve("uno:socket,host=localhost,port=2002;urp;StarOffice.ComponentContext")
        except Exception: time.sleep(1)
    raise SystemExit("LibreOffice is not listening on port 2002")
class EB:
    def __init__(self,path):
        ctx=connect()
        smgr=ctx.ServiceManager
        desk=smgr.createInstanceWithContext("com.sun.star.frame.Desktop",ctx)
        self.doc=desk.loadComponentFromURL(uno.systemPathToFileUrl(path),"_blank",0,(pv("Hidden",True),pv("MacroExecutionMode",0)))
        self.doc.calculateAll()
    def sh(self,n): return self.doc.Sheets.getByName(n)
    def set(self,sheet,ref,val):
        c=self.sh(sheet).getCellRangeByName(ref)
        if isinstance(val,str): c.setString(val)
        else: c.setValue(val)
    def get(self,sheet,ref):
        c=self.sh(sheet).getCellRangeByName(ref)
        if c.getError(): return f"ERR{c.getError()}"
        t=c.getType().value
        if t=="VALUE": return c.getValue()
        if t=="FORMULA": return c.getValue() if c.FormulaResultType2==1 else c.getString()
        return c.getString()
    def calc(self): self.doc.calculateAll()
def _isnum(c):
    try:
        float(c.getString().replace(',','')); return True
    except: 
        return c.FormulaResultType2.value=="VALUE" if hasattr(c,'FormulaResultType2') else False
