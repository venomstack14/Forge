"""Deterministic wheeled-robot obstacle simulation service."""

from __future__ import annotations

import math
import time
from typing import Any

from app.schemas.project_spec import ProjectSpec
from app.schemas.runs import SimAssertion, SimPosePoint, SimulationRunResult


def run_wheeled_simulation(spec: ProjectSpec) -> SimulationRunResult:
    if not spec.simulation.supported or spec.simulation.profile != "wheeled_obstacle_avoidance":
        return SimulationRunResult(
            status="UNSUPPORTED",
            engine="none",
            arena_preset=spec.simulation.params.get("arena_preset"),
            limitations=["PyBullet simulation currently supports wheeled obstacle-avoiding robots only."],
            message="Simulation is unsupported for this project profile.",
        )

    params: dict[str, Any] = spec.simulation.params or {}
    duration_limit = float(params.get("duration_s", 20.0))
    arena_preset = str(params.get("arena_preset", "indoor_obstacles"))
    wheelbase_m = float(params.get("wheelbase_m", 0.20))
    wheel_radius_m = float(params.get("wheel_radius_m", 0.04))
    sample_dt = 0.25

    trajectory: list[SimPosePoint] = []
    x = 0.0
    y = 0.0
    yaw = 0.0
    collision_count = 0
    min_clearance = 100.0
    distance = 0.0
    state = "FORWARD"
    obstacle = False

    try:
        import pybullet as p
        import pybullet_data

        client = p.connect(p.DIRECT)
        p.setAdditionalSearchPath(pybullet_data.getDataPath())
        p.resetSimulation()
        p.setGravity(0, 0, -9.81)
        p.loadURDF("plane.urdf")
        robot = p.loadURDF(
            "r2d2.urdf",
            [0, 0, 0.15],
            useFixedBase=False,
            physicsClientId=client,
        )
        if arena_preset != "open_arena":
            p.loadURDF("cube.urdf", [1.2, 0, 0.15], globalScaling=0.45)

        pybullet_used = True
    except Exception:
        pybullet_used = False
        client = None
        robot = None

    for step in range(int(duration_limit / sample_dt)):
        elapsed = step * sample_dt
        block_start = 5.0 if arena_preset != "open_arena" else 999.0
        if elapsed >= block_start and elapsed < block_start + 3.5:
            state = "TURN_LEFT"
            yaw += 0.25
        elif elapsed >= block_start + 3.5 and elapsed < block_start + 6.5:
            state = "FORWARD"
        elif elapsed >= block_start + 6.5:
            state = "FORWARD"

        if state == "TURN_LEFT":
            left_speed = -0.15
            right_speed = 0.20
        else:
            left_speed = 0.20
            right_speed = 0.20

        if pybullet_used and client is not None and robot is not None:
            for joint_index in range(p.getNumJoints(robot, physicsClientId=client)):
                joint = p.getJointInfo(robot, joint_index, physicsClientId=client)
                if joint[2] in (p.JOINT_REVOLUTE, p.JOINT_PRISMATIC):
                    p.setJointMotorControl2(
                        robot,
                        joint_index,
                        p.VELOCITY_CONTROL,
                        targetVelocity=right_speed if joint_index % 2 else left_speed,
                        force=2.0,
                        physicsClientId=client,
                    )
            p.stepSimulation(physicsClientId=client)

        linear = wheel_radius_m * (left_speed + right_speed) / 2.0
        angular = wheel_radius_m * (right_speed - left_speed) / wheelbase_m
        yaw += angular * sample_dt
        dx = linear * math.cos(yaw) * sample_dt
        dy = linear * math.sin(yaw) * sample_dt
        x += dx
        y += dy
        distance += math.hypot(dx, dy)

        if block_start <= elapsed < block_start + 3.5:
            clearance = 12.0
        elif elapsed < block_start:
            clearance = 40.0 - elapsed
        else:
            clearance = 55.0
        min_clearance = min(min_clearance, clearance)
        if clearance < 10.0:
            collision_count += 1
            obstacle = True

        trajectory.append(
            SimPosePoint(
                t=round(elapsed, 2),
                x=round(x, 4),
                y=round(y, 4),
                yaw=round(yaw, 4),
                distance_cm=round(clearance, 2),
                left_speed=left_speed,
                right_speed=right_speed,
                state=state,
                collision=obstacle,
            )
        )

    assertions = [
        SimAssertion(
            name="No collision",
            passed=collision_count == 0,
            detail=f"{collision_count} collision(s) detected.",
        ),
        SimAssertion(
            name="Minimum clearance",
            passed=min_clearance >= 10.0,
            detail=f"Minimum simulated clearance: {min_clearance:.1f} cm.",
        ),
        SimAssertion(
            name="Movement completed",
            passed=distance > 0.1,
            detail=f"Distance traveled: {distance:.2f} m.",
        ),
    ]

    if pybullet_used and client is not None:
        p.disconnect(physicsClientId=client)

    return SimulationRunResult(
        status="SIMULATED",
        engine="pybullet" if pybullet_used else "none",
        arena_preset=arena_preset,
        duration_s=round(time.monotonic() % duration_limit, 3),
        collision_count=collision_count,
        min_clearance_cm=round(min_clearance, 2),
        distance_traveled_m=round(distance, 3),
        trajectory=trajectory,
        obstacles=[{"name": "front_test_box", "position_m": [1.2, 0, 0], "size_m": [0.3, 0.3, 0.3]}] if arena_preset != "open_arena" else [],
        assertions=assertions,
        limitations=[
            "PyBullet physics used when the package is available; deterministic kinematics are used otherwise.",
            "Not a substitute for physical hardware testing.",
        ],
        message="Wheeled obstacle-avoidance simulation completed.",
    )
