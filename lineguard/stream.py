"""Replay historical readings over MQTT or consume them through the inference API."""
import argparse
import json
import os
from time import sleep

import paho.mqtt.client as mqtt
import requests

from .data import OUT
from .service import active, bundle, replay


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["publish","consume"])
    parser.add_argument("--host",default=os.getenv("MQTT_HOST","localhost"))
    parser.add_argument("--count",type=int,default=120)
    parser.add_argument("--interval",type=float,default=.25)
    args = parser.parse_args()
    topic = "lineguard/replay/boiler"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if args.mode == "consume":
        def connected(client, userdata, flags, reason_code, properties):
            client.subscribe(topic,qos=1)
        def received(client, userdata, msg):
            try:
                event = json.loads(msg.payload)
                r = requests.post(os.getenv("LINEGUARD_API","http://localhost:8765")+"/predict/anomaly",
                                  json={"sensors":event["sensors"]}, timeout=3)
                r.raise_for_status()
                print(event["at"], r.json()["status"], flush=True)
            except (ValueError, KeyError, requests.RequestException) as exc:
                print(f"Replay processing suspended: {exc}",flush=True)
        client.on_connect,client.on_message = connected,received
    client.connect(args.host)
    if args.mode=="consume":
        client.loop_forever()
        return
    client.loop_start()
    try:
        version = active()
        for at,row in replay(version)[bundle(version)["monitor"]["tags"]].head(args.count).iterrows():
            client.publish(topic,json.dumps({"at":at.isoformat(),"sensors":row.to_dict()}),qos=1).wait_for_publish(5)
            sleep(args.interval)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__=="__main__":
    main()
