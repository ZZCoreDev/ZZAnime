#!/bin/bash
# encender.sh <imagen de sistema> <modelo>: enciende un aparato simulado y espera a que esté listo.
set -euo pipefail
IMAGE=$1; MODEL=$2; SDK=$ANDROID_HOME; BIN=$SDK/cmdline-tools/latest/bin
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' | sudo tee /etc/udev/rules.d/99-kvm4all.rules >/dev/null
sudo udevadm control --reload-rules; sudo udevadm trigger --name-match=kvm; sleep 1
# The newer devices ask for more than 7 GB free: out go things of this throwaway machine that nobody uses here. Only in the cloud.
[ "${GITHUB_ACTIONS:-}" = true ] && sudo rm -rf /usr/share/dotnet /opt/ghc /usr/local/.ghcup "$SDK/ndk" /usr/share/swift
# (yes) dies when sdkmanager ends, and that is not a failure: what counts is that the image is there.
for i in 1 2 3; do (set +o pipefail; yes 2>/dev/null | "$BIN/sdkmanager" --install platform-tools emulator "$IMAGE" > /tmp/sdk.log 2>&1 || true); [ -f "$SDK/${IMAGE//;//}/package.xml" ] && break; [ "$i" = 3 ] && { echo "No se pudo bajar $IMAGE"; tail -c 400 /tmp/sdk.log; exit 3; }; sleep 10; done
export ANDROID_AVD_HOME=$HOME/.android/avd; mkdir -p "$ANDROID_AVD_HOME" # both programs must look in the same place
echo no | "$BIN/avdmanager" create avd --force -n zz -k "$IMAGE" -d "$MODEL" >/dev/null
echo "$SDK/platform-tools" >> "${GITHUB_PATH:-/dev/null}"; export PATH="$SDK/platform-tools:$PATH"
nohup "$SDK/emulator/emulator" -avd zz -no-window -gpu swiftshader_indirect -no-audio -no-boot-anim -no-snapshot -camera-back none -accel on -memory 3072 > /tmp/emulator.log 2>&1 &
PID=$!; (while sleep 3; do kill -0 $PID 2>/dev/null || { adb kill-server; break; }; done) >/dev/null 2>&1 & # if the device dies, no waiting for it
timeout 300 adb wait-for-device || { grep -E "FATAL|ERROR|panic" /tmp/emulator.log | tail -5; exit 3; }
for i in $(seq 1 100); do [ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ] && break; [ "$i" = 100 ] && { grep -E "FATAL|ERROR|panic" /tmp/emulator.log | tail -5; exit 3; }; sleep 3; done
for s in window_animation_scale transition_animation_scale animator_duration_scale; do adb shell settings put global $s 0 || true; done
adb shell settings put global hide_error_dialogs 1 || true # «System UI isn't responding» of a slow machine must not cover our screen
adb shell settings put secure immersive_mode_confirmations confirmed || true
# It says it is on while it is still loading: until its home screen settles, nothing is asked of it.
for i in $(seq 1 20); do adb shell dumpsys cpuinfo 2>/dev/null | grep -m1 TOTAL | grep -qE '^ *([0-9]|[1-3][0-9])(\.[0-9]+)?%' && break; sleep 5; done
adb shell input keyevent 82 || true; sleep 5
echo "Listo: Android $(adb shell getprop ro.build.version.release | tr -d '\r')"
