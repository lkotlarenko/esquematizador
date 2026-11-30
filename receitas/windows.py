"""Windows shortcut and taskbar identity; executed only with explicit user consent."""

APP_ID = 'EsquematizadorReceitas.Desktop'

# WScript.Shell sets the shortcut icon but cannot set PKEY_AppUserModel_ID.
# Set the property on the actual IShellLink via its IPropertyStore interface.
SHORTCUT_SCRIPT = r"""
$ErrorActionPreference='Stop'
$shell=New-Object -ComObject WScript.Shell
$desktop=$shell.SpecialFolders.Item('Desktop')
if (-not (Test-Path -LiteralPath $desktop)) { throw 'Desktop' }
$path=Join-Path $desktop 'Esquematizador de Receitas.lnk'
$link=$shell.CreateShortcut($path)
$link.TargetPath=$env:RECEITAS_PYTHONW
$link.Arguments=([string][char]34+$env:RECEITAS_ARCHIVE+[char]34)
$link.WorkingDirectory=(Split-Path -Parent $env:RECEITAS_ARCHIVE)
$link.IconLocation=($env:RECEITAS_ICON+',0')
$link.Description='Esquematizador de Receitas'
$link.Save()
[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($link)
try {
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
public static class ReceitasShortcut {
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    private class ShellLink {}
    [StructLayout(LayoutKind.Sequential, Pack=4)]
    private struct Key { public Guid fmtid; public uint pid; }
    [StructLayout(LayoutKind.Sequential)]
    private struct Value { public ushort vt, a, b, c; public IntPtr ptr, extra; }
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Store {
        [PreserveSig] int GetCount(out uint n);
        [PreserveSig] int GetAt(uint i, out Key k);
        [PreserveSig] int GetValue(ref Key k, out Value v);
        [PreserveSig] int SetValue(ref Key k, ref Value v);
        [PreserveSig] int Commit();
    }
    public static void SetId(string path, string id) {
        object obj=new ShellLink();
        try {
            IPersistFile file=(IPersistFile)obj;
            file.Load(path,2);
            Store store=(Store)obj;
            Key key=new Key {fmtid=new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"),pid=5};
            Value val=new Value {vt=31,ptr=Marshal.StringToCoTaskMemUni(id)};
            try {
                Marshal.ThrowExceptionForHR(store.SetValue(ref key,ref val));
                Marshal.ThrowExceptionForHR(store.Commit());
                file.Save(path,true);
            } finally { Marshal.FreeCoTaskMem(val.ptr); }
        } finally { Marshal.FinalReleaseComObject(obj); }
    }
}
'@
[ReceitasShortcut]::SetId($path,$env:RECEITAS_APP_ID)
} catch {
    # The usable WScript shortcut already exists; report partial success.
    exit 2
}
"""
