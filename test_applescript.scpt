#!/usr/bin/osascript
# 애플스크립트를 이용해 블루투스 설정에서 특정 기기를 지우는 매크로
# macOS 버전에 따라 UI 경로가 다를 수 있음 (이 스크립트는 Ventura/Sonoma 등 System Settings 기준)

on run argv
    if (count of argv) = 0 then
        set deviceName to "Kodak Instant - 919C"
    else
        set deviceName to item 1 of argv
    end if

    tell application "System Settings"
        activate
        delay 1
    end tell

    tell application "System Events"
        tell process "System Settings"
            -- 블루투스 탭으로 이동
            click menu item "Bluetooth" of menu "View" of menu bar 1
            delay 2
            
            -- 기기 찾기 로직 (UI 스크립팅은 매우 불안정함)
            -- 여기서는 개념 증명만 하고, 실제 적용은 파이썬 라이브러리로 우회하는 것을 추천
        end tell
    end tell
end run
