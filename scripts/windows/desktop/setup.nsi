Unicode true
RequestExecutionLevel user
Name "Langflow"
OutFile "LangflowSetup.exe"
!define APP_DIR "$LOCALAPPDATA\Programs\LangflowDesktop"
ShowInstDetails show
!include "LogicLib.nsh"
!include "x64.nsh"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\LangflowDesktop"
!define VERSION "1.14.1"

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "Langflow"
  StrCpy $INSTDIR "${APP_DIR}"
  ${IfNot} ${IsNativeAMD64}
    MessageBox MB_ICONSTOP "Langflow requires x64 Windows." /SD IDOK
    Abort
  ${EndIf}
  ; WebView2 ships with Windows 11. Avoid pywebview's legacy IE fallback.
  ReadRegStr $0 HKLM "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${EndIf}
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    MessageBox MB_ICONSTOP "Install the Microsoft Edge WebView2 Runtime, then run Setup again." /SD IDOK
    Abort
  ${EndIf}
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "uv.exe"
  File "uv-license.txt"
  ; Keep the managed interpreter private. Do not change PATH or the user's Python.
  System::Call 'Kernel32::SetEnvironmentVariable(t "UV_PYTHON_INSTALL_DIR", t "$INSTDIR\python") i.r0'
  System::Call 'Kernel32::SetEnvironmentVariable(t "UV_PYTHON_BIN_DIR", t "$INSTDIR\bin") i.r0'
  DetailPrint "Installing Python 3.12..."
  nsExec::ExecToLog '"$PLUGINSDIR\uv.exe" venv --no-config --no-project --managed-python --python 3.12 --allow-existing "$INSTDIR\runtime"'
  Pop $0
  StrCmp $0 0 0 failed
  DetailPrint "Installing Langflow and the desktop window. This can take several minutes..."
  nsExec::ExecToLog '"$PLUGINSDIR\uv.exe" pip install --no-config --python "$INSTDIR\runtime\Scripts\python.exe" langflow==${VERSION} pywebview==6.2.1 pywin32==312'
  Pop $0
  StrCmp $0 0 0 failed
  SetOutPath "$INSTDIR"
  File "launcher.py"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Langflow.lnk" "$INSTDIR\runtime\Scripts\pythonw.exe" '"$INSTDIR\launcher.py"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "Langflow Desktop"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  IfSilent done
  Exec '"$INSTDIR\runtime\Scripts\pythonw.exe" "$INSTDIR\launcher.py"'
  Goto done
failed:
  MessageBox MB_ICONSTOP "Installation failed. Check the details and your network connection, then run Setup again." /SD IDOK
  SetErrorLevel 1
  Abort
done:
SectionEnd

Section "Uninstall"
  StrCpy $INSTDIR "${APP_DIR}"
  Delete "$SMPROGRAMS\Langflow.lnk"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  Delete "$INSTDIR\launcher.py"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\bin"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
