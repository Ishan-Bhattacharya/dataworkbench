!macro StopEngine
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  StrCpy $R9 0
  ${While} $R9 < 60
    ${IfNot} ${FileExists} "$INSTDIR\engine\engine.exe"
      ${ExitWhile}
    ${EndIf}
    ClearErrors
    FileOpen $R8 "$INSTDIR\engine\engine.exe" a
    ${IfNot} ${Errors}
      FileClose $R8
      ${ExitWhile}
    ${EndIf}
    Sleep 250
    IntOp $R9 $R9 + 1
  ${EndWhile}
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro StopEngine
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro StopEngine
!macroend
