TEST_MODE = False

import time
import threading
import tkinter as tk

import board
import busio
import digitalio
import adafruit_max31865

import RPi.GPIO as GPIO


# ============================
# Constants
# ============================
QDOT_NET = 245.0  # W, assumed net heat transfer rate from heater
HEATER_PIN = 17

HEATER_ACTIVE_HIGH = True

RTD1_OFFSET_C = 0.0
RTD2_OFFSET_C = 0.0


# ============================
# RTD Setup
# ============================
sensor1 = None
sensor2 = None

if not TEST_MODE:
    spi = busio.SPI(board.SCK, board.MOSI, board.MISO)

    cs1 = digitalio.DigitalInOut(board.D5)
    cs2 = digitalio.DigitalInOut(board.D6)

    sensor1 = adafruit_max31865.MAX31865(
        spi,
        cs1,
        rtd_nominal=100.0,
        ref_resistor=430.0
    )

    sensor2 = adafruit_max31865.MAX31865(
        spi,
        cs2,
        rtd_nominal=100.0,
        ref_resistor=430.0
    )

    sensor1.wires = 4
    sensor2.wires = 4


# ============================
# Shared Data
# ============================
data = {
    "initial_temp": None,
    "final_temp": None,
    "delta_t": None,
    "flow_rate": 0.0,
    "qdot_net": QDOT_NET,
    "cp_calculated": None,
    "enthalpy": None,
    "heater_on": False,
    "status": "Starting..."
}

data_lock = threading.Lock()


# ============================
# GPIO Setup
# ============================
if not TEST_MODE:
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    GPIO.setup(HEATER_PIN, GPIO.OUT)

    GPIO.output(
        HEATER_PIN,
        GPIO.LOW if HEATER_ACTIVE_HIGH else GPIO.HIGH
    )


# ============================
# Heater Control
# ============================
def set_heater(state: bool):
    state = bool(state)

    if TEST_MODE:
        with data_lock:
            data["heater_on"] = state
        return

    if HEATER_ACTIVE_HIGH:
        GPIO.output(HEATER_PIN, GPIO.HIGH if state else GPIO.LOW)
    else:
        GPIO.output(HEATER_PIN, GPIO.LOW if state else GPIO.HIGH)

    with data_lock:
        data["heater_on"] = state


def get_heater_status():
    if TEST_MODE:
        with data_lock:
            return data["heater_on"]

    pin_state = GPIO.input(HEATER_PIN)

    if HEATER_ACTIVE_HIGH:
        return pin_state == GPIO.HIGH
    else:
        return pin_state == GPIO.LOW


# ============================
# Manual Flow Input
# ============================
def set_manual_flow():
    try:
        entered_flow = float(flow_entry.get())

        if entered_flow < 0:
            entered_flow = 0.0

        with data_lock:
            data["flow_rate"] = entered_flow
            data["status"] = f"Manual flow set to {entered_flow:.4f} kg/s"

    except ValueError:
        with data_lock:
            data["status"] = "Invalid flow rate entered"


# ============================
# Temperature / Calculations
# ============================
def apply_rtd_calibration(temp1_raw, temp2_raw):
    temp1_corr = temp1_raw + RTD1_OFFSET_C
    temp2_corr = temp2_raw + RTD2_OFFSET_C
    return temp1_corr, temp2_corr


def calculate_cp(qdot_net, flow_kg_s, delta_t_c):
    # cp = Qdot_net / (mdot * deltaT)
    if flow_kg_s <= 0 or abs(delta_t_c) < 0.0001:
        return None

    return qdot_net / (flow_kg_s * delta_t_c)


def calculate_enthalpy(qdot_net, flow_kg_s):
    # h = Qdot_net / mdot
    if flow_kg_s <= 0:
        return None

    return qdot_net / flow_kg_s


# ============================
# Sensor Loop
# ============================
def sensor_loop():
    while True:
        try:
            if TEST_MODE:
                temp1_raw = 20.0 + (time.time() % 5)
                temp2_raw = 30.0 + (time.time() % 5)
            else:
                temp1_raw = sensor1.temperature
                temp2_raw = sensor2.temperature

            temp1, temp2 = apply_rtd_calibration(temp1_raw, temp2_raw)
            delta_t = temp2 - temp1

            with data_lock:
                flow = data["flow_rate"]
                qdot_net = data["qdot_net"]

            heater_on = get_heater_status()

            cp_calculated = calculate_cp(qdot_net, flow, delta_t)
            enthalpy = calculate_enthalpy(qdot_net, flow)

            with data_lock:
                data["initial_temp"] = temp1
                data["final_temp"] = temp2
                data["delta_t"] = delta_t
                data["cp_calculated"] = cp_calculated
                data["enthalpy"] = enthalpy
                data["heater_on"] = heater_on
                data["status"] = "TEST MODE" if TEST_MODE else "live update ok"

        except Exception as e:
            with data_lock:
                data["status"] = f"Read error: {e}"

        time.sleep(1)


# ============================
# GUI
# ============================
root = tk.Tk()
root.title("Echogen Display")
root.attributes("-fullscreen", True)
root.configure(bg="#000000")

title_label = tk.Label(
    root,
    text="Echogen Calorimeter Monitor",
    font=("Arial", 34, "bold"),
    fg="white",
    bg="#000000"
)
title_label.pack(pady=(25, 15))

main_frame = tk.Frame(root, bg="#000000")
main_frame.pack(expand=True)

initial_label = tk.Label(
    main_frame,
    text="Temperature In: --.-- °C",
    font=("Arial", 30, "bold"),
    fg="#5FD7FF",
    bg="#000000"
)
initial_label.pack(pady=10)

final_label = tk.Label(
    main_frame,
    text="Temperature Out: --.-- °C",
    font=("Arial", 30, "bold"),
    fg="#FFA94D",
    bg="#000000"
)
final_label.pack(pady=10)

delta_label = tk.Label(
    main_frame,
    text="Temperature Difference: --.-- °C",
    font=("Arial", 30, "bold"),
    fg="#FFD166",
    bg="#000000"
)
delta_label.pack(pady=10)

cp_label = tk.Label(
    main_frame,
    text="Calculated Specific Heat: ----.- J/(kg*C)",
    font=("Arial", 30, "bold"),
    fg="#B388FF",
    bg="#000000"
)
cp_label.pack(pady=10)

heater_label = tk.Label(
    main_frame,
    text="Heater: OFF",
    font=("Arial", 28, "bold"),
    fg="#FFFFFF",
    bg="#000000"
)
heater_label.pack(pady=10)


# ============================
# Manual Flow Entry
# ============================
flow_input_frame = tk.Frame(main_frame, bg="#000000")
flow_input_frame.pack(pady=(20, 10))

flow_entry_label = tk.Label(
    flow_input_frame,
    text="Manual Flow Rate (kg/s):",
    font=("Arial", 20, "bold"),
    fg="white",
    bg="#000000"
)
flow_entry_label.grid(row=0, column=0, padx=10)

flow_entry = tk.Entry(
    flow_input_frame,
    font=("Arial", 20),
    width=10
)
flow_entry.insert(0, "0.0000")
flow_entry.grid(row=0, column=1, padx=10)

flow_button = tk.Button(
    flow_input_frame,
    text="Set Flow",
    font=("Arial", 16, "bold"),
    command=set_manual_flow,
    bg="#333333",
    fg="white",
    width=10
)
flow_button.grid(row=0, column=2, padx=10)


# ============================
# Heater Buttons
# ============================
button_frame = tk.Frame(main_frame, bg="#000000")
button_frame.pack(pady=(20, 10))

heater_on_button = tk.Button(
    button_frame,
    text="Heater ON",
    font=("Arial", 16, "bold"),
    command=lambda: set_heater(True),
    bg="#4A2222",
    fg="white",
    width=12
)
heater_on_button.grid(row=0, column=0, padx=10)

heater_off_button = tk.Button(
    button_frame,
    text="Heater OFF",
    font=("Arial", 16, "bold"),
    command=lambda: set_heater(False),
    bg="#444444",
    fg="white",
    width=12
)
heater_off_button.grid(row=0, column=1, padx=10)

status_label = tk.Label(
    root,
    text="Starting...",
    font=("Arial", 16),
    fg="#CCCCCC",
    bg="#000000"
)
status_label.pack(side="bottom", pady=(10, 25))


# ============================
# GUI Update Loop
# ============================
def update_gui():
    with data_lock:
        initial_temp = data["initial_temp"]
        final_temp = data["final_temp"]
        delta_t = data["delta_t"]
        cp_calculated = data["cp_calculated"]
        heater_on = data["heater_on"]
        status = data["status"]

    if initial_temp is not None:
        initial_label.config(text=f"Temperature In: {initial_temp:.2f} °C")

    if final_temp is not None:
        final_label.config(text=f"Temperature Out: {final_temp:.2f} °C")

    if delta_t is not None:
        delta_label.config(text=f"Temperature Difference: {delta_t:.2f} °C")

    if cp_calculated is not None:
        cp_label.config(
            text=f"Calculated Specific Heat: {cp_calculated:.1f} J/(kg*C)"
        )
    else:
        cp_label.config(
            text="Calculated Specific Heat: ----.- J/(kg*C)"
        )

    heater_label.config(text=f"Heater: {'ON' if heater_on else 'OFF'}")
    status_label.config(text=status)

    root.after(500, update_gui)


def close_app(event=None):
    root.destroy()


root.bind("<Escape>", close_app)

set_heater(False)

threading.Thread(target=sensor_loop, daemon=True).start()
update_gui()

try:
    root.mainloop()

finally:
    if not TEST_MODE:
        try:
            set_heater(False)
        except Exception:
            pass

        GPIO.cleanup()