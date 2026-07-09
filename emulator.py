import json
import time
import random
import math
import paho.mqtt.client as mqtt
import os

ACCESS_TOKEN = os.environ.get("TB_ACCESS_TOKEN", "")
if not ACCESS_TOKEN:
    raise ValueError("Установите ваш токен за место TB_ACCESS_TOKEN")
BROKER_HOST = "localhost"
BROKER_PORT = 1883
PUBLISH_PERIOD_SEC = 2.0

# mqtt connection: 

client = mqtt.Client()
client.username_pw_set(ACCESS_TOKEN)

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Успешно подключились к ThingsBoard по MQTT")
    else:
        print(f"Ошибка подключения, код: {rc}")

client.on_connect = on_connect
client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
client.loop_start() 

# status of installation model:

supply_temp = 18.0        
setpoint = 22.0          
outdoor_temp = 5.0       
filter_dp = 50.0          
run_seconds = 0.0       
is_running = True         
alarm_active = False      
filter_clogged = False    

TAU = 60.0                
FILTER_LIFETIME_SEC = 3600.0  
DP_CLEAN = 50.0           
DP_ALARM_THRESHOLD = 250.0 

print("Эмулятор запущен. Для остановки нажмите Ctrl+C")

# main:

try:
    while True:
        dt = PUBLISH_PERIOD_SEC

        # outdoor temp
        outdoor_temp += random.gauss(0, 0.03)
        outdoor_temp = max(-25, min(35, outdoor_temp))  # Almaty climate

        # temp
        # exponential approximation formula
        supply_temp += (setpoint - supply_temp) * (1 - math.exp(-dt / TAU))
        supply_temp += random.gauss(0, 0.05)  # небольшой шум датчика

        # filter clogging
        if is_running:
            run_seconds += dt
        progress = min(1.0, run_seconds / FILTER_LIFETIME_SEC)
        filter_dp = DP_CLEAN + progress * (DP_ALARM_THRESHOLD - DP_CLEAN) * 1.3
        filter_dp += random.gauss(0, 1.0)
        filter_clogged = filter_dp >= DP_ALARM_THRESHOLD

        # filter is clogged and we replaced it
        if filter_clogged and random.random() < 0.02:
            run_seconds = 0.0
            print("Фильтр заменён, счётчик засорения сброшен")

        # fan speed 
        demand = abs(setpoint - supply_temp)
        supply_fan_rpm = 1200 + demand * 150 + random.gauss(0, 15)
        exhaust_fan_rpm = supply_fan_rpm * 0.93 + random.gauss(0, 15)

        if not is_running:
            supply_fan_rpm = 0
            exhaust_fan_rpm = 0

        # dampers and valves
        damper_pos = max(0, min(100, 50 + (setpoint - outdoor_temp) * 1.5))
        heating_valve = max(0, min(100, (setpoint - supply_temp) * 25))
        cooling_valve = max(0, min(100, (supply_temp - setpoint) * 25))

        # humidity simulation 
        humidity = 45 + 5 * math.sin(time.time() / 300) + random.gauss(0, 0.5)
        humidity = max(20, min(80, humidity))

        # emergency
        alarm_active = filter_clogged or (is_running and supply_fan_rpm < 300)

        # telemetry:

        payload = {
            "supplyTemp": round(supply_temp, 2),
            "outdoorTemp": round(outdoor_temp, 2),
            "setpoint": setpoint,
            "supplyFanRpm": round(supply_fan_rpm),
            "exhaustFanRpm": round(exhaust_fan_rpm),
            "filterDp": round(filter_dp, 1),
            "damperPos": round(damper_pos, 1),
            "heatingValve": round(heating_valve, 1),
            "coolingValve": round(cooling_valve, 1),
            "humidity": round(humidity, 1),
            "running": is_running,
            "alarm": alarm_active,
            "filterClogged": filter_clogged,
        }

        # sending to ThingsBoard
        client.publish("v1/devices/me/telemetry", json.dumps(payload), qos=1)
        print(payload)

        time.sleep(dt)

except KeyboardInterrupt:
    print("Остановка эмулятора...")
    client.loop_stop()
    client.disconnect()