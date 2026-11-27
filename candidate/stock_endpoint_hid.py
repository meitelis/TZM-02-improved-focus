"""Windows native HID transport, with report-ID zero and bounded I/O.
Hardware transport not validated here; installer requires exact preflight readback.
"""
import ctypes as C
from ctypes import wintypes as W
import os

VID_PID = 'vid_0483&pid_5710'
SERIAL = '46HK780912'
INVALID = C.c_void_p(-1).value

class GUID(C.Structure):
    _fields_ = [('Data1', W.DWORD), ('Data2', W.WORD), ('Data3', W.WORD), ('Data4', C.c_ubyte * 8)]

class Interface(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('InterfaceClassGuid', GUID), ('Flags', W.DWORD), ('Reserved', C.c_size_t)]

class Overlapped(C.Structure):
    _fields_ = [('Internal', C.c_size_t), ('InternalHigh', C.c_size_t), ('Offset', W.DWORD), ('OffsetHigh', W.DWORD), ('hEvent', W.HANDLE)]


def _api():
    if os.name != 'nt':
        raise OSError('native HID is Windows-only')
    k, s, h = [C.WinDLL(n, use_last_error=True) for n in ('kernel32','setupapi','hid')]
    def sig(lib, name, restype, *args):
        f = getattr(lib, name); f.restype = restype; f.argtypes = args
    p = C.c_void_p; d = W.DWORD; b = W.BOOL; handle = W.HANDLE
    sig(h,'HidD_GetHidGuid',None,C.POINTER(GUID))
    sig(s,'SetupDiGetClassDevsW',handle,C.POINTER(GUID),W.LPCWSTR,handle,d)
    sig(s,'SetupDiEnumDeviceInterfaces',b,handle,p,C.POINTER(GUID),d,C.POINTER(Interface))
    sig(s,'SetupDiGetDeviceInterfaceDetailW',b,handle,C.POINTER(Interface),p,d,C.POINTER(d),p)
    sig(s,'SetupDiDestroyDeviceInfoList',b,handle)
    sig(k,'CreateFileW',handle,W.LPCWSTR,d,d,p,d,d,handle)
    sig(k,'CloseHandle',b,handle)
    sig(h,'HidD_GetSerialNumberString',C.c_ubyte,handle,p,d)
    sig(h,'HidD_GetPreparsedData',C.c_ubyte,handle,C.POINTER(p))
    sig(h,'HidD_FreePreparsedData',C.c_ubyte,p)
    sig(h,'HidP_GetCaps',C.c_long,p,p)
    sig(k,'CreateEventW',handle,p,b,b,W.LPCWSTR)
    sig(k,'ReadFile',b,handle,p,d,C.POINTER(d),C.POINTER(Overlapped))
    sig(k,'WriteFile',b,handle,p,d,C.POINTER(d),C.POINTER(Overlapped))
    sig(k,'WaitForSingleObject',d,handle,d)
    sig(k,'CancelIoEx',b,handle,C.POINTER(Overlapped))
    sig(k,'GetOverlappedResult',b,handle,C.POINTER(Overlapped),C.POINTER(d),b)
    return k,s,h


def paths():
    _,s,h = _api(); g=GUID(); h.HidD_GetHidGuid(C.byref(g))
    ds=s.SetupDiGetClassDevsW(C.byref(g),None,None,0x12)
    if ds==INVALID: raise C.WinError(C.get_last_error())
    out=[]
    try:
        idx=0
        while True:
            it=Interface();it.cbSize=C.sizeof(it)
            if not s.SetupDiEnumDeviceInterfaces(ds,None,C.byref(g),idx,C.byref(it)):
                if C.get_last_error()==259: break
                raise C.WinError(C.get_last_error())
            idx+=1
            need=W.DWORD()
            if s.SetupDiGetDeviceInterfaceDetailW(ds,C.byref(it),None,0,C.byref(need),None) or C.get_last_error()!=122:
                raise OSError('unexpected interface detail query')
            if need.value<8: raise OSError('invalid interface detail size')
            buf=C.create_string_buffer(need.value)
            W.DWORD.from_buffer(buf).value=8 if C.sizeof(C.c_void_p)==8 else 6
            if not s.SetupDiGetDeviceInterfaceDetailW(ds,C.byref(it),buf,need.value,None,None):
                raise C.WinError(C.get_last_error())
            path=C.wstring_at(C.addressof(buf)+4)
            if VID_PID in path.lower():out.append(path)
    finally:s.SetupDiDestroyDeviceInfoList(ds)
    return out


def frame(packet):
    if len(packet)!=64:raise ValueError('expected 64-byte packet')
    return b'\0'+packet


def unframe(report):
    if len(report)!=65 or report[0]!=0:raise OSError('unexpected HID report framing')
    return report[1:]


class NativeHID:
    def __init__(self,path):
        self.k,_,h=_api();self.handle=self.k.CreateFileW(path,0xc0000000,3,None,3,0x40000000,None)
        if self.handle==INVALID:raise C.WinError(C.get_last_error())
        try:
            serial=C.create_unicode_buffer(128)
            if not h.HidD_GetSerialNumberString(self.handle,serial,C.sizeof(serial)) or serial.value!=SERIAL:
                raise OSError('unexpected HID serial number')
            pp=C.c_void_p()
            if not h.HidD_GetPreparsedData(self.handle,C.byref(pp)):raise OSError('HID caps unavailable')
            try:
                caps=(C.c_ushort*32)()
                if h.HidP_GetCaps(pp,caps)!=0x00110000 or tuple(caps[2:4])!=(65,65):
                    raise OSError('unexpected HID input/output report sizes')
            finally:h.HidD_FreePreparsedData(pp)
        except BaseException:
            self.close();raise

    def close(self):
        if self.handle!=INVALID:
            self.k.CloseHandle(self.handle);self.handle=INVALID

    def _io(self,writing,report,timeout):
        k=self.k;buf=C.create_string_buffer(report,len(report));done=W.DWORD();ov=Overlapped()
        ov.hEvent=k.CreateEventW(None,True,False,None)
        if not ov.hEvent:raise C.WinError(C.get_last_error())
        try:
            fn=k.WriteFile if writing else k.ReadFile
            if not fn(self.handle,buf,len(report),C.byref(done),C.byref(ov)):
                err=C.get_last_error()
                if err!=997:raise C.WinError(err)
                if k.WaitForSingleObject(ov.hEvent,timeout)!=0:
                    k.CancelIoEx(self.handle,C.byref(ov));k.GetOverlappedResult(self.handle,C.byref(ov),C.byref(done),True)
                    raise TimeoutError('HID report wait failed; never retry a programming packet')
                if not k.GetOverlappedResult(self.handle,C.byref(ov),C.byref(done),False):raise C.WinError(C.get_last_error())
            if done.value!=len(report):raise OSError('short HID transfer')
            return bytes(buf.raw)
        finally:k.CloseHandle(ov.hEvent)

    def write(self,ep,packet,timeout):
        if ep!=1:raise ValueError('unexpected endpoint')
        self._io(True,frame(packet),timeout);return 64

    def read(self,ep,n,timeout):
        if (ep,n)!=(0x81,64):raise ValueError('unexpected endpoint or length')
        return unframe(self._io(False,bytes(65),timeout))


def cold_dock():
    input('Disconnect USB dock, then press Enter. ')
    if paths():raise OSError('HID adapter still present; no reports sent')
    input('Reconnect USB dock, wait for Windows enumeration, then press Enter. ')
    matches=paths()
    if len(matches)!=1:raise OSError('expected exactly one native HID interface; check device driver')
    return NativeHID(matches[0])
