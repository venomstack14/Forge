"""Deterministic CAD blueprint enricher ensuring rich 3D holograms for complex archetypes."""

from __future__ import annotations

from app.schemas.hologram import HoloBlueprint, HoloConnector, HoloNode
from app.schemas.project_spec import ProjectSpec


def _robot_arm_blueprint() -> HoloBlueprint:
    return HoloBlueprint(
        archetype="custom",
        subtitle="6-DOF Articulated Arm — Enriched Parametric CAD",
        camera_distance=3.3,
        target_y=0.9,
        nodes=[
            HoloNode(id="arm_base_plate", name="Weighted Base Plate", role="Anti-tip mounting base", feasibility="BUILDABLE_NOW", shape="hex_plate", position=(0, 0.05, 0), size=(0.86, 0.08, 0.86), material="carbon"),
            HoloNode(id="arm_yaw_ring", name="J1 Base Yaw Turntable", role="360° base rotation servo", feasibility="BUILDABLE_NOW", shape="cylinder", position=(0, 0.16, 0), size=(0.46, 0.14, 0.46), material="titanium", spin_axis="y", spin_speed=0.35),
            HoloNode(id="arm_shoulder_hub", name="J2 Shoulder Servo Housing", role="Primary lift actuator (MG996R)", feasibility="ADVANCED", shape="beveled_box", position=(0, 0.34, 0), size=(0.34, 0.24, 0.28), material="gold"),
            HoloNode(id="arm_upper_strut_l", name="Upper Arm Strut L", role="CNC aluminum link", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(-0.15, 0.72, -0.05), rotation=(0.15, 0, 0), size=(0.06, 0.68, 0.14), material="titanium"),
            HoloNode(id="arm_upper_strut_r", name="Upper Arm Strut R", role="CNC aluminum link", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(0.15, 0.72, -0.05), rotation=(0.15, 0, 0), size=(0.06, 0.68, 0.14), material="titanium"),
            HoloNode(id="arm_elbow_joint", name="J3 Elbow Servo (MG996R)", role="Elbow pitch actuator", feasibility="ADVANCED", shape="cylinder", position=(0, 1.06, -0.1), rotation=(0, 0, 1.57), size=(0.24, 0.36, 0.24), material="gold"),
            HoloNode(id="arm_forearm", name="Forearm Boom", role="Reaches target workspace", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(0, 1.24, 0.28), rotation=(1.1, 0, 0), size=(0.18, 0.66, 0.14), material="carbon"),
            HoloNode(id="arm_wrist_pitch", name="J4/J5 Wrist Gimbal", role="End-effector orientation", feasibility="ADVANCED", shape="sphere", position=(0, 1.4, 0.62), size=(0.2, 0.2, 0.2), material="gold"),
            HoloNode(id="arm_wrist_roll", name="J6 Roll Collar", role="Gripper axial roll", feasibility="ADVANCED", shape="torus", position=(0, 1.4, 0.76), size=(0.18, 0.025, 0.18), material="emissive_cyan"),
            HoloNode(id="arm_claw_l", name="Gripper Jaw L", role="Parallel grasping finger", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(-0.09, 1.4, 0.94), size=(0.04, 0.09, 0.26), material="titanium"),
            HoloNode(id="arm_claw_r", name="Gripper Jaw R", role="Parallel grasping finger", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(0.09, 1.4, 0.94), size=(0.04, 0.09, 0.26), material="titanium"),
            HoloNode(id="arm_ctrl_pcb", name="ESP32 + PCA9685 Driver Box", role="16-ch I2C PWM controller", feasibility="BUILDABLE_NOW", shape="pcb", position=(0.56, 0.12, 0.25), size=(0.34, 0.05, 0.26), material="pcb_dark"),
        ],
        connectors=[
            HoloConnector(from_pos=(0.45, 0.12, 0.2), to_pos=(0.0, 0.34, 0.0), mid_lift=0.12, color="#ebf510"),
            HoloConnector(from_pos=(0.0, 0.34, 0.0), to_pos=(0.0, 1.06, -0.1), mid_lift=0.18, color="#5ce1ff"),
            HoloConnector(from_pos=(0.0, 1.06, -0.1), to_pos=(0.0, 1.4, 0.62), mid_lift=0.15, color="#5ce1ff"),
        ],
    )


def _mars_rover_blueprint() -> HoloBlueprint:
    wheels = []
    for side_label, sz in (("L", -0.58), ("R", 0.58)):
        for ax_label, sx in (("F", 0.62), ("M", 0.0), ("R", -0.62)):
            wheels.append(
                HoloNode(
                    id=f"rv_w_{ax_label}{side_label}",
                    name=f"Wheel {ax_label}{side_label}",
                    role="High-traction terrain wheel",
                    feasibility="BUILDABLE_NOW",
                    shape="wheel",
                    position=(sx, 0.18, sz),
                    size=(0.32, 0.32, 0.12),
                    material="rubber",
                    spin_axis="z",
                    spin_speed=-0.9,
                )
            )
    return HoloBlueprint(
        archetype="custom",
        subtitle="6-Wheel Solar Rover — Enriched Parametric CAD",
        camera_distance=3.35,
        target_y=0.52,
        nodes=[
            HoloNode(id="rv_hull", name="Main Avionics Deck", role="Protected electronics chassis", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(0, 0.44, 0), size=(1.32, 0.22, 0.78), material="titanium"),
            HoloNode(id="rv_solar_wing", name="Solar Panel Wing Array", role="6V/12V photovoltaic trickle charge", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(-0.18, 0.6, 0), size=(0.9, 0.03, 0.96), material="pcb_dark"),
            HoloNode(id="rv_mast", name="Sensor & Camera Mast", role="Elevated weather & stereo optic mast", feasibility="BUILDABLE_NOW", shape="cylinder", position=(0.45, 0.88, 0.18), size=(0.055, 0.68, 0.055), material="gold"),
            HoloNode(id="rv_head", name="Weather & Optic Head (BME280)", role="Environmental + obstacle sensing", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(0.45, 1.22, 0.18), size=(0.24, 0.14, 0.3), material="titanium"),
            HoloNode(id="rv_lens", name="Optical Sensor Dome", role="Forward terrain vision", feasibility="ADVANCED", shape="dome", position=(0.57, 1.22, 0.18), rotation=(0, 0, -1.57), size=(0.11, 0.09, 0.11), material="glass"),
            HoloNode(id="rv_lora", name="LoRa 433MHz Telemetry Antenna", role="Long-range ground link", feasibility="ADVANCED", shape="cylinder", position=(-0.54, 0.96, -0.26), size=(0.025, 0.72, 0.025), material="emissive_cyan"),
            HoloNode(id="rv_bogie_l", name="Rocker-Bogie Strut L", role="Passive terrain suspension", feasibility="ADVANCED", shape="beveled_box", position=(0, 0.31, -0.46), size=(1.26, 0.055, 0.07), material="carbon"),
            HoloNode(id="rv_bogie_r", name="Rocker-Bogie Strut R", role="Passive terrain suspension", feasibility="ADVANCED", shape="beveled_box", position=(0, 0.31, 0.46), size=(1.26, 0.055, 0.07), material="carbon"),
            HoloNode(id="rv_bat", name="Protected Li-ion Battery Bay", role="Night-time energy storage", feasibility="BUILDABLE_NOW", shape="beveled_box", position=(-0.22, 0.32, 0), size=(0.48, 0.14, 0.38), material="gold", safety_tags=["lithium_battery"]),
            *wheels,
        ],
        connectors=[
            HoloConnector(from_pos=(-0.18, 0.6, 0), to_pos=(-0.22, 0.38, 0), mid_lift=0.06, color="#ebf510"),
            HoloConnector(from_pos=(0.45, 0.56, 0.18), to_pos=(0.45, 1.2, 0.18), mid_lift=0.02, color="#5ce1ff"),
            HoloConnector(from_pos=(-0.54, 0.56, -0.26), to_pos=(-0.54, 0.96, -0.26), mid_lift=0.0, color="#2ef2b8"),
        ],
    )


def enrich_hologram_blueprint(spec: ProjectSpec) -> ProjectSpec:
    """Upgrade sparse AI-generated blueprints for known complex archetypes."""
    bp = spec.holo_blueprint
    if bp is not None and len(bp.nodes) >= 10:
        return spec

    haystack = f"{spec.metadata.title} {spec.metadata.user_prompt} {spec.metadata.summary}".lower()
    if any(k in haystack for k in ("robotic arm", "robot arm", "6-dof", "6 dof", "manipulator", "gripper")):
        spec.holo_blueprint = _robot_arm_blueprint()
    elif any(k in haystack for k in ("mars rover", "6-wheel", "6 wheel", "desert rover", "rocker-bogie", "solar rover")):
        spec.holo_blueprint = _mars_rover_blueprint()
    return spec
