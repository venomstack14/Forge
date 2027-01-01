import { useEffect, useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {
  Bot,
  CheckCircle2,
  ChevronRight,
  CircuitBoard,
  Cpu,
  Play,
  Radio,
  Rotate3D,
  Send,
  ShieldAlert,
  TriangleAlert,
  Zap,
} from 'lucide-react'
import './App.css'

type Tab = 'Chat' | 'Parts' | 'Wiring' | 'Assembly' | 'Code' | 'Simulation' | 'Bring-up'

type ProjectSpec = {
  metadata: { id: string; title: string; summary: string; category: string; skill_level: string; budget_inr?: number }
  modules: Array<{ id: string; name: string; description: string; feasibility: string; feasibility_reason: string; safety_tags: string[]; safety_steps: string[] }>
  parts: Array<{ instance_id: string; library_id: string; name: string; category: string; qty: number; role: string; verified: boolean; unit_price_inr: number; datasheet_url?: string; unverified_reason?: string }>
  connections: Array<{ id: string; from_part: string; from_pin: string; to_part: string; to_pin: string; net_type: string; signal_name: string; voltage_v: number }>
  power_rails: Array<{ name: string; voltage_v: number; max_current_ma: number; estimated_draw_ma: number }>
  firmware: { board_env: string; status: string; files: Array<{ path: string; language: string; content: string }>; last_compile?: any }
  assembly_steps: Array<{ step_number: number; title: string; instruction: string; tools: string[]; safety_note?: string }>
  simulation: { supported: boolean; profile: string; status: string; params: Record<string, any>; last_run?: any }
  bringup_checklist: Array<{ id: string; phase: string; title: string; instruction: string; expected_result: string; completed: boolean }>
  verification: { spec_status: string; rules_status: string; firmware_status: string; simulation_status: string; hardware_status: string; notes: string[] }
  rule_report?: { status: string; error_count: number; warning_count: number; info_count: number; findings: Array<{ severity: string; rule_code: string; message: string; suggestion: string }> }
  holo_blueprint?: { subtitle: string; camera_distance: number; target_y: number; nodes: Array<{ id: string; name: string; role: string; shape: string; position: [number, number, number]; size: [number, number, number]; material: string; rotation?: [number, number, number]; feasibility: string }> }
}

type ClarifyResponse = {
  summary: string
  honest_note: string
  detected_safety_tags: string[]
  initial_modules: Array<{ name: string; feasibility: string; reason: string }>
  questions: Array<{ id: string; question: string; options: string[]; required: boolean }>
}

const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const demoProject: ProjectSpec = {
  metadata: { id: 'demo-obstacle-rover', title: 'Obstacle Avoidance Rover', summary: 'A safe two-wheel ESP32 rover prototype with ultrasonic sensing.', category: 'wheeled_robot', skill_level: 'beginner', budget_inr: 4500 },
  modules: [{ id: 'drive', name: 'Drive & Sensing', description: 'Wheels, ultrasonic sensor, ESP32 control.', feasibility: 'BUILDABLE_NOW', feasibility_reason: 'Standard beginner robotics parts.', safety_tags: ['lithium_battery', 'sharp_moving_parts'], safety_steps: ['Use a protected battery and keep fingers clear of wheels.'] }],
  parts: [
    { instance_id: 'mcu_1', library_id: 'esp32_devkit_v1', name: 'ESP32 DevKit v1', category: 'mcu', qty: 1, role: 'Controller', verified: true, unit_price_inr: 399 },
    { instance_id: 'us_1', library_id: 'hcsr04_ultrasonic', name: 'HC-SR04', category: 'sensor', qty: 1, role: 'Obstacle sensing', verified: true, unit_price_inr: 79 },
    { instance_id: 'drv_1', library_id: 'l298n_driver', name: 'L298N Motor Driver', category: 'motor_driver', qty: 1, role: 'Motor control', verified: true, unit_price_inr: 175 },
  ],
  connections: [
    { id: 'c1', from_part: 'mcu_1', from_pin: 'GPIO13', to_part: 'us_1', to_pin: 'TRIG', net_type: 'digital', signal_name: 'TRIG', voltage_v: 3.3 },
  ],
  power_rails: [{ name: '5V Logic Rail', voltage_v: 5, max_current_ma: 2000, estimated_draw_ma: 450 }],
  firmware: { board_env: 'esp32dev', status: 'NOT_RUN', files: [{ path: 'src/main.cpp', language: 'cpp', content: '// ESP32 obstacle rover\n#include <Arduino.h>\n\nvoid setup() {\n  Serial.begin(115200);\n}\n\nvoid loop() {\n  Serial.println(\"Forge demo ready\");\n  delay(1000);\n}\n' }] },
  assembly_steps: [
    { step_number: 1, title: 'Mount the chassis', instruction: 'Fit motors and wheels to the chassis, then verify free wheel rotation.', tools: ['Screwdriver', 'Hex keys'] },
    { step_number: 2, title: 'Install electronics', instruction: 'Mount the motor driver and ESP32 above the battery rail.', tools: ['Standoffs', 'Cable ties'] },
    { step_number: 3, title: 'Complete wiring', instruction: 'Follow the wiring canvas and verify common ground before powering.', tools: ['Multimeter'] },
  ],
  simulation: { supported: true, profile: 'wheeled_obstacle_avoidance', status: 'NOT_RUN', params: { arena_preset: 'indoor_obstacles', duration_s: 20, wheelbase_m: 0.20, wheel_radius_m: 0.04 } },
  bringup_checklist: [
    { id: 'b1', phase: 'inspection', title: 'Inspect polarity', instruction: 'Verify battery, buck converter, and sensor polarity.', expected_result: 'No reversed or exposed conductors.', completed: false },
    { id: 'b2', phase: 'power_no_load', title: 'Measure the 5V rail', instruction: 'Power with no motors and measure the regulated rail.', expected_result: 'Approximately 5.0 V DC.', completed: false },
  ],
  verification: { spec_status: 'SAMPLE', rules_status: 'NOT_RUN', firmware_status: 'NOT_RUN', simulation_status: 'NOT_RUN', hardware_status: 'NOT_TESTED', notes: ['Demo project shown before a live LLM key is configured.'] },
  holo_blueprint: { subtitle: 'Parametric Rover Workshop', camera_distance: 3.4, target_y: 0.35, nodes: [
    { id: 'hull', name: 'Chassis', role: 'Main electronics deck', shape: 'beveled_box', position: [0, 0.28, 0], size: [1.3, 0.18, 0.75], material: 'carbon', feasibility: 'BUILDABLE_NOW' },
    { id: 'front', name: 'Ultrasonic Sensor', role: 'Forward obstacle sensing', shape: 'beveled_box', position: [0.72, 0.38, 0], size: [0.12, 0.18, 0.42], material: 'titanium', feasibility: 'BUILDABLE_NOW' },
  ] },
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { headers: { 'Content-Type': 'application/json' }, ...options })
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }))
    throw new Error(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail))
  }
  return response.json()
}

function HoloNodeView({ node }: { node: NonNullable<ProjectSpec['holo_blueprint']>['nodes'][number] }) {
  const color = node.material === 'carbon' ? '#30363a' : node.material === 'rubber' ? '#17191a' : '#8ed9ff'
  return (
    <mesh position={node.position} rotation={node.rotation || [0, 0, 0]}>
      {node.shape === 'cylinder' ? <cylinderGeometry args={[node.size[0] / 2, node.size[0] / 2, node.size[1], 24]} /> :
        node.shape === 'sphere' ? <sphereGeometry args={[node.size[0] / 2, 24, 16]} /> :
          node.shape === 'wheel' ? <cylinderGeometry args={[node.size[0] / 2, node.size[0] / 2, node.size[2], 24]} /> :
            <boxGeometry args={node.size} />}
      <meshStandardMaterial color={color} metalness={0.45} roughness={0.28} />
    </mesh>
  )
}

export default function App() {
  const [tab, setTab] = useState<Tab>('Chat')
  const [prompt, setPrompt] = useState('')
  const [messages, setMessages] = useState<Array<{ role: 'user' | 'assistant'; text: string }>>([
    { role: 'assistant', text: 'Describe a hardware project. I’ll clarify the build, then generate a grounded Forge specification.' },
  ])
  const [clarify, setClarify] = useState<ClarifyResponse | null>(null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [project, setProject] = useState<ProjectSpec>(demoProject)
  const [health, setHealth] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [source, setSource] = useState(demoProject.firmware.files[0]?.content || '')

  useEffect(() => {
    api<any>('/api/health').then(setHealth).catch(() => setHealth({ status: 'offline' }))
  }, [])

  useEffect(() => {
    setSource(project.firmware.files.find((f) => f.path === 'src/main.cpp')?.content || project.firmware.files[0]?.content || '')
  }, [project])

  const wiringNodes = useMemo<Node[]>(() => project.parts.map((part, index) => ({
    id: part.instance_id,
    position: { x: 90 + (index % 3) * 270, y: 90 + Math.floor(index / 3) * 180 },
    data: { label: `${part.name}\n${part.instance_id}` },
  })), [project.parts])

  const wiringEdges = useMemo<Edge[]>(() => project.connections.map((connection) => ({
    id: connection.id,
    source: connection.from_part,
    target: connection.to_part,
    label: `${connection.signal_name} · ${connection.from_pin} → ${connection.to_pin}`,
  })), [project.connections])

  async function runClarify() {
    if (!prompt.trim()) return
    setBusy(true); setError('')
    setMessages((items) => [...items, { role: 'user', text: prompt }])
    try {
      const result = await api<ClarifyResponse>('/api/projects/clarify', { method: 'POST', body: JSON.stringify({ prompt }) })
      setClarify(result)
      setMessages((items) => [...items, { role: 'assistant', text: result.summary }])
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  async function generate() {
    setBusy(true); setError('')
    try {
      const clarifications = Object.entries(answers).map(([id, answer]) => ({ id, question: clarify?.questions.find((q) => q.id === id)?.question || id, answer, required: false }))
      const result = await api<{ spec: ProjectSpec }>('/api/projects/generate', { method: 'POST', body: JSON.stringify({ prompt, clarifications }) })
      setProject(result.spec)
      setMessages((items) => [...items, { role: 'assistant', text: `Generated ${result.spec.metadata.title}. Open the tabs to inspect parts, wiring, code, and bring-up steps.` }])
      setTab('Parts')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  async function runRules() {
    setBusy(true); setError('')
    try {
      const report = await api<ProjectSpec['rule_report']>('/api/projects/check', { method: 'POST', body: JSON.stringify(project) })
      setProject((item) => ({ ...item, rule_report: report, verification: { ...item.verification, rules_status: report?.status || 'NOT_RUN' } }))
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  async function compileCode() {
    setBusy(true); setError('')
    const nextProject = { ...project, firmware: { ...project.firmware, files: project.firmware.files.map((file) => file.path === 'src/main.cpp' ? { ...file, content: source } : file) } }
    try {
      const result = await api<any>('/api/projects/compile', { method: 'POST', body: JSON.stringify(nextProject) })
      setProject((item) => ({ ...item, firmware: { ...item.firmware, status: result.status, last_compile: result }, verification: { ...item.verification, firmware_status: result.status } }))
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  async function runSimulation() {
    setBusy(true); setError('')
    try {
      const result = await api<any>('/api/projects/simulate', { method: 'POST', body: JSON.stringify(project) })
      setProject((item) => ({ ...item, simulation: { ...item.simulation, status: result.status, last_run: result }, verification: { ...item.verification, simulation_status: result.status } }))
    } catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }

  const tabs: Tab[] = ['Chat', 'Parts', 'Wiring', 'Assembly', 'Code', 'Simulation', 'Bring-up']

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand"><div className="brand-mark"><Zap size={18} /></div><div><strong>FORGE</strong><span>HARDWARE WORKBENCH</span></div></div>
        <nav className="tabs">{tabs.map((item) => <button key={item} className={tab === item ? 'active' : ''} onClick={() => setTab(item)}>{item}</button>)}</nav>
        <div className="status"><span className={health?.status === 'ok' ? 'online' : 'offline'} />{health?.status === 'ok' ? 'ENGINE ONLINE' : 'ENGINE OFFLINE'}</div>
      </header>

      {health?.status === 'offline' && <div className="banner"><Radio size={16} /> Backend offline. Start FastAPI on <code>127.0.0.1:8000</code>.</div>}
      {health?.status === 'ok' && !health.llm_configured && <div className="banner warning"><ShieldAlert size={16} /> Add a real NVIDIA or Gemini API key to `.env` to enable generation.</div>}
      {error && <div className="error-banner"><TriangleAlert size={16} />{error}<button onClick={() => setError('')}>Dismiss</button></div>}

      <main className="workbench">
        {tab === 'Chat' && (
          <section className="chat-layout">
            <aside className="chat-project">
              <div className="eyebrow">ACTIVE PROJECT</div>
              <h2>{project.metadata.title}</h2>
              <p>{project.metadata.summary}</p>
              <div className="meta-grid"><div><span>FEASIBILITY</span><strong>{project.modules.filter((m) => m.feasibility === 'BUILDABLE_NOW').length ? 'BUILDABLE NOW' : 'REVIEW'}</strong></div><div><span>EST. BUDGET</span><strong>{project.metadata.budget_inr ? `₹${project.metadata.budget_inr.toLocaleString('en-IN')}` : 'TBD'}</strong></div></div>
              {project.modules.map((module) => <div className="module-card" key={module.id}><div><CircuitBoard size={16} /><strong>{module.name}</strong></div><span className={`feasibility ${module.feasibility.toLowerCase()}`}>{module.feasibility}</span></div>)}
            </aside>
            <div className="chat-panel">
              <div className="messages">{messages.map((message, index) => <div className={`message ${message.role}`} key={index}>{message.role === 'assistant' && <div className="bot-avatar"><Bot size={18} /></div>}<div>{message.text}</div></div>)}</div>
              {clarify && <div className="clarify-card"><div className="eyebrow">FORGE CLARIFICATIONS</div><p>{clarify.honest_note}</p>{clarify.questions.map((question) => <div className="question" key={question.id}><label>{question.question}</label><div className="options">{question.options.map((option) => <button key={option} className={answers[question.id] === option ? 'selected' : ''} onClick={() => setAnswers((a) => ({ ...a, [question.id]: option }))}>{option}</button>)}</div></div>)}</div>}
              <div className="composer">
                <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Describe what you want to build..." onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); clarify ? generate() : runClarify() } }} />
                <button className="send" disabled={busy} onClick={clarify ? generate : runClarify}>{busy ? 'WORKING...' : clarify ? 'GENERATE' : <><Send size={17} /> ANALYZE</>}</button>
              </div>
            </div>
          </section>
        )}

        {tab === 'Parts' && <section className="panel-page"><div className="panel-head"><div><div className="eyebrow">PROJECT BOM</div><h1>Parts & Budget</h1></div><div className="total">₹{project.parts.reduce((sum, part) => sum + part.unit_price_inr * part.qty, 0).toLocaleString('en-IN')}<span> verified estimates</span></div></div><div className="parts-table"><div className="table-row table-header"><span>PART</span><span>ROLE</span><span>QTY</span><span>UNIT</span><span>STATUS</span></div>{project.parts.map((part) => <div className="table-row" key={part.instance_id}><span><strong>{part.name}</strong><small>{part.library_id}</small></span><span>{part.role}</span><span>{part.qty}</span><span>₹{part.unit_price_inr}</span><span className={part.verified ? 'verified' : 'unverified'}>{part.verified ? <><CheckCircle2 size={15} /> VERIFIED</> : <><TriangleAlert size={15} /> UNVERIFIED</>}</span></div>)}</div></section>}

        {tab === 'Wiring' && <section className="wiring-page"><div className="wiring-toolbar"><div><div className="eyebrow">NETLIST VIEW</div><h1>Wiring Diagram</h1></div><button onClick={runRules} disabled={busy}><Zap size={16} /> RUN RULE CHECK</button></div><div className="wiring-grid"><div className="flow"><ReactFlow nodes={wiringNodes} edges={wiringEdges} fitView><Background /><Controls /><MiniMap /></ReactFlow></div><aside className="findings"><div className="finding-status"><span className={`status-pill ${project.rule_report?.status?.toLowerCase() || 'pending'}`}>{project.rule_report?.status || 'NOT RUN'}</span><strong>{project.rule_report?.error_count ?? 0} ERRORS · {project.rule_report?.warning_count ?? 0} WARNINGS</strong></div>{project.rule_report?.findings.map((finding, i) => <div className={`finding ${finding.severity}`} key={i}><strong>{finding.rule_code}</strong><p>{finding.message}</p><small>{finding.suggestion}</small></div>) || <div className="empty-findings"><ShieldAlert size={24} />Run the deterministic checker to inspect pins, voltage, GND, I2C, and power rails.</div>}</aside></div></section>}

        {tab === 'Assembly' && <section className="assembly-page"><div className="assembly-stage"><Canvas camera={{ position: [3.2, 2.2, 3.2], fov: 38 }}><color attach="background" args={['#090c0d']} /><ambientLight intensity={1.2} /><directionalLight position={[3, 5, 3]} intensity={2} /><gridHelper args={[5, 20, '#1b4d52', '#132022']} />{project.holo_blueprint?.nodes.map((node) => <HoloNodeView node={node} key={node.id} />)}<OrbitControls /></Canvas><div className="stage-overlay"><div className="eyebrow">3D HOLOGRAM</div><h2>{project.holo_blueprint?.subtitle || 'Assembly Preview'}</h2></div></div><aside className="assembly-steps"><div className="eyebrow">ASSEMBLY SEQUENCE</div>{project.assembly_steps.map((step) => <div className="assembly-step" key={step.step_number}><div className="step-number">{String(step.step_number).padStart(2, '0')}</div><div><h3>{step.title}</h3><p>{step.instruction}</p><small>{step.tools.join(' · ')}</small></div></div>)}</aside></section>}

        {tab === 'Code' && <section className="code-page"><div className="code-toolbar"><div><div className="eyebrow">FIRMWARE</div><h1>{project.firmware.board_env}</h1></div><button onClick={compileCode} disabled={busy}><Play size={16} /> COMPILE / REPAIR</button></div><div className="code-grid"><div className="file-tree"><button className="selected"><Cpu size={15} />src/main.cpp</button><button><Cpu size={15} />platformio.ini</button></div><textarea className="code-editor" value={source} onChange={(event) => setSource(event.target.value)} spellCheck={false} /><aside className="compile-log"><div className="compile-status"><span className={`status-pill ${project.firmware.status.toLowerCase()}`}>{project.firmware.status}</span></div>{project.firmware.last_compile?.attempts?.map((attempt: any) => <div className="attempt" key={attempt.attempt_no}><strong>Attempt {attempt.attempt_no}</strong><span className={attempt.status}>{attempt.status}</span>{attempt.errors?.slice(0, 3).map((item: string, i: number) => <p key={i}>{item}</p>)}</div>) || <p className="log-placeholder">Run PlatformIO to create a verified compile result. The system stops after five attempts.</p>}</aside></div></section>}

        {tab === 'Simulation' && <section className="simulation-page"><div className="sim-stage"><div className="arena-grid">{project.simulation.last_run?.trajectory?.slice(-100).map((point: any, i: number) => <span key={i} className={point.collision ? 'collision' : ''} style={{ left: `${50 + point.x * 25}%`, top: `${50 - point.y * 25}%` }} />)}<div className="robot"><ChevronRight size={20} /></div></div></div><aside className="sim-results"><div className="eyebrow">PYBULLET / KINEMATIC RUNNER</div><h1>Obstacle Avoidance</h1><button onClick={runSimulation} disabled={busy || !project.simulation.supported}><Play size={16} /> RUN SIMULATION</button>{project.simulation.last_run ? <><div className="sim-metrics"><div><strong>{project.simulation.last_run.distance_traveled_m?.toFixed(2)} m</strong><span>Distance</span></div><div><strong>{project.simulation.last_run.min_clearance_cm?.toFixed(1)} cm</strong><span>Clearance</span></div><div><strong>{project.simulation.last_run.collision_count}</strong><span>Collisions</span></div></div>{project.simulation.last_run.assertions?.map((assertion: any) => <div className={`assertion ${assertion.passed ? 'pass' : 'fail'}`} key={assertion.name}>{assertion.passed ? <CheckCircle2 size={16} /> : <TriangleAlert size={16} />}<div><strong>{assertion.name}</strong><p>{assertion.detail}</p></div></div>)}</> : <div className="empty-findings"><Rotate3D size={24} />Run a simulation to generate trajectory and assertions.</div>}</aside></section>}

        {tab === 'Bring-up' && <section className="panel-page"><div className="panel-head"><div><div className="eyebrow">SAFETY CHECKLIST</div><h1>Bring-up & Hardware Verification</h1></div><div className="hardware-status">{project.verification.hardware_status.replaceAll('_', ' ')}</div></div><div className="bringup-list">{project.bringup_checklist.map((item) => <label className={`bringup-item ${item.completed ? 'completed' : ''}`} key={item.id}><input type="checkbox" checked={item.completed} onChange={(event) => setProject((current) => ({ ...current, bringup_checklist: current.bringup_checklist.map((check) => check.id === item.id ? { ...check, completed: event.target.checked } : check) }))} /><span className="checkbox"><CheckCircle2 size={16} /></span><div><span className="phase">{item.phase.replaceAll('_', ' ')}</span><h3>{item.title}</h3><p>{item.instruction}</p><small>Expected: {item.expected_result}</small></div></label>)}</div></section>}
      </main>
    </div>
  )
}
