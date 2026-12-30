import optuna
import subprocess
import re
import time
import tempfile
import os

def measure_latency(params):
    """
    Запускает пару ffmpeg (отправитель + получатель) с заданными параметрами
    и возвращает измеренную задержку (в мс). Использует -debug_ts на получателе.
    """
    # Параметры отправителя
    sender_cmd = [
        "ffmpeg", "-re",
        "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30",
        "-c:v", "libx264",
        "-preset", params["preset"],
        "-tune", params["tune"],
        "-bf", str(params["bf"]),
        "-g", str(params["g"]),
        "-flags", "+low_delay",
        "-fflags", "+nobuffer+flush_packets",
        "-muxdelay", "0",
        "-f", "mpegts", "udp://127.0.0.1:12345"
    ]
    # Параметры получателя (добавляем -debug_ts)
    receiver_cmd = [
        "ffmpeg",
        "-fflags", "nobuffer",
        "-flags", "low_delay",
        "-analyzeduration", "100000",
        "-probesize", "32768",
        "-i", "udp://127.0.0.1:12345",
        "-debug_ts",
        "-f", "null", "-"
    ]
    # Запускаем получатель в фоне (он будет ждать поток), затем отправитель
    receiver = subprocess.Popen(receiver_cmd, stderr=subprocess.PIPE, text=True)
    time.sleep(0.5)  # даём получателю время открыть порт
    sender = subprocess.Popen(sender_cmd, stderr=subprocess.DEVNULL, text=True)
    time.sleep(3)  # тестовое окно (можно увеличить для стабильности)
    sender.terminate()
    # Даём получателю корректно завершиться и собрать лог
    time.sleep(0.5)
    receiver.terminate()
    _, stderr = receiver.communicate(timeout=5)
    # Парсим последнюю строку с latency(total:...)
    latencies = re.findall(r"latency\(total:([0-9.]+)ms", stderr)
    if latencies:
        # Берём медиану или последнее значение; для простоты — последнее
        return float(latencies[-1])
    return float("inf")  # если не удалось измерить

def objective(trial):
    params = {
        "preset": trial.suggest_categorical("preset", ["ultrafast", "veryfast", "fast"]),
        "tune": trial.suggest_categorical("tune", ["zerolatency", "fastdecode"]),
        "bf": trial.suggest_categorical("bf", [0, 1]),  # 0 — без B-кадров
        "g": trial.suggest_categorical("g", [10, 30, 60]),
        # Можно добавить и другие параметры, но осторожно с размерностью
    }
    try:
        latency = measure_latency(params)
    except Exception:
        return float("inf")
    return latency  # Optuna минимизирует

if __name__ == "__main__":
    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=30)  # 30 испытаний — компромисс
    print("Лучшая задержка (мс):", study.best_value)
    print("Лучшие параметры:", study.best_params)