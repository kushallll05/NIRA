document.addEventListener('DOMContentLoaded', () => {
    // Canvas & Ambient Particles
    const canvas = document.getElementById('ambient-canvas');
    let ctx = canvas ? canvas.getContext('2d') : null;
    let particles = [];
    let animFrameId = null;

    // HUD Top Elements
    const hudModeVal = document.getElementById('hud-mode-val');
    const hudUptimeVal = document.getElementById('hud-uptime-val');
    const hudTicksVal = document.getElementById('hud-ticks-val');
    const hudIntegrityVal = document.getElementById('hud-integrity-val');
    const btnTacticalSync = document.getElementById('btn-tactical-sync');
    const btnTacticalKillswitch = document.getElementById('btn-tactical-killswitch');

    // Central Core Elements
    const coreStatusTitle = document.getElementById('core-status-title');
    const coreStatusSubtitle = document.getElementById('core-status-subtitle');

    // Spatial Readout Elements
    const rHealthStatus = document.getElementById('r-health-status');
    const rHeartbeatGap = document.getElementById('r-heartbeat-gap');
    const rRuntimeState = document.getElementById('r-runtime-state');
    const rPendingCount = document.getElementById('r-pending-count');
    const rPendingPreview = document.getElementById('r-pending-preview');
    const rStreamTicker = document.getElementById('r-stream-ticker');
    const pipApprovalPulse = document.getElementById('pip-approval-pulse');
    const dockApprovalsBadge = document.getElementById('dock-approvals-badge');

    // Navigation & View Containers
    const dockButtons = document.querySelectorAll('.dock-btn');
    const consoleViews = document.querySelectorAll('.spatial-console-view');

    // Consoles & Matrix Views
    const spatialApprovalsGrid = document.getElementById('spatial-approvals-grid');
    const spatialAuditSearch = document.getElementById('spatial-audit-search');
    const spatialAuditTbody = document.getElementById('spatial-audit-tbody');
    const spatialIntegrityList = document.getElementById('spatial-integrity-list');
    const btnSpatialIntegrityScan = document.getElementById('btn-spatial-integrity-scan');
    const spatialRecCoordinator = document.getElementById('spatial-rec-coordinator');
    const spatialRecReports = document.getElementById('spatial-rec-reports');
    const spatialEvolutionTbody = document.getElementById('spatial-evolution-tbody');
    const btnSpatialDbBackup = document.getElementById('btn-spatial-db-backup');
    const spatialBackupOutput = document.getElementById('spatial-backup-output');
    const prgStateVal = document.getElementById('prg-state-val');
    const prgMemVal = document.getElementById('prg-mem-val');
    const spatialRiskRules = document.getElementById('spatial-risk-rules');
    const spatialToolRules = document.getElementById('spatial-tool-rules');

    // Directive Terminal
    const directiveInput = document.getElementById('directive-input');
    const btnTransmitDirective = document.getElementById('btn-transmit-directive');
    const directiveFeedbackLine = document.getElementById('directive-feedback-line');

    // Killswitch Modal
    const tacticalKillswitchModal = document.getElementById('tactical-killswitch-modal');
    const btnAbortKillswitch = document.getElementById('btn-abort-killswitch');
    const btnEngageKillswitch = document.getElementById('btn-engage-killswitch');
    const stopReasonTerminal = document.getElementById('stop-reason-terminal');

    let cachedAudits = [];
    let isEmergencyStopped = false;

    // Ambient Hologram Canvas
    function initAmbientCanvas() {
        if (!canvas || !ctx) return;
        const resize = () => {
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
        };
        resize();
        window.addEventListener('resize', resize);

        const count = Math.min(45, Math.floor(window.innerWidth / 30));
        particles = [];
        for (let i = 0; i < count; i++) {
            particles.push({
                x: Math.random() * canvas.width,
                y: Math.random() * canvas.height,
                vx: (Math.random() - 0.5) * 0.35,
                vy: (Math.random() - 0.5) * 0.35,
                r: Math.random() * 1.4 + 0.6,
                alpha: Math.random() * 0.3 + 0.1
            });
        }

        const renderCanvas = () => {
            if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
            ctx.clearRect(0, 0, canvas.width, canvas.height);

            for (let i = 0; i < particles.length; i++) {
                const p = particles[i];
                p.x += p.vx;
                p.y += p.vy;

                if (p.x < 0) p.x = canvas.width;
                if (p.x > canvas.width) p.x = 0;
                if (p.y < 0) p.y = canvas.height;
                if (p.y > canvas.height) p.y = 0;

                ctx.fillStyle = `rgba(0, 240, 255, ${p.alpha})`;
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
                ctx.fill();

                for (let j = i + 1; j < particles.length; j++) {
                    const p2 = particles[j];
                    const dx = p.x - p2.x;
                    const dy = p.y - p2.y;
                    const dist = Math.sqrt(dx * dx + dy * dy);
                    if (dist < 90) {
                        ctx.strokeStyle = `rgba(0, 240, 255, ${0.05 * (1 - dist / 90)})`;
                        ctx.lineWidth = 0.5;
                        ctx.beginPath();
                        ctx.moveTo(p.x, p.y);
                        ctx.lineTo(p2.x, p2.y);
                        ctx.stroke();
                    }
                }
            }
            animFrameId = requestAnimationFrame(renderCanvas);
        };
        renderCanvas();
    }

    // Spatial Navigation Dock Switching
    dockButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            dockButtons.forEach(b => b.classList.remove('active'));
            consoleViews.forEach(v => v.classList.remove('active'));

            btn.classList.add('active');
            const targetId = btn.getAttribute('data-target');
            const targetEl = document.getElementById(targetId);
            if (targetEl) targetEl.classList.add('active');
        });
    });

    // Formatting & Sanitizing
    function formatSeconds(secs) {
        if (!secs || isNaN(secs)) return '00:00:00';
        const h = Math.floor(secs / 3600).toString().padStart(2, '0');
        const m = Math.floor((secs % 3600) / 60).toString().padStart(2, '0');
        const s = Math.floor(secs % 60).toString().padStart(2, '0');
        return `${h}:${m}:${s}`;
    }

    function escapeHtml(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // Primary Sync Loop
    async function syncAll() {
        await Promise.allSettled([
            fetchDashboard(),
            fetchTelemetry(),
            fetchAudits(),
            fetchRecovery(),
            fetchEvolution()
        ]);
    }

    // API: Dashboard
    async function fetchDashboard() {
        try {
            const res = await fetch('/api/dashboard');
            if (!res.ok) return;
            const data = await res.json();
            renderDashboardState(data);
        } catch (err) {
            hudModeVal.textContent = 'DISCONNECTED';
            hudModeVal.className = 'tag-val text-red';
        }
    }

    // API: Telemetry
    async function fetchTelemetry() {
        try {
            const res = await fetch('/api/telemetry');
            if (!res.ok) return;
            const tele = await res.json();
            hudUptimeVal.textContent = formatSeconds(tele.uptime);
            hudTicksVal.textContent = tele.tick_count;

            if (!isEmergencyStopped) {
                const modeStr = (tele.mode || 'IDLE').toUpperCase();
                hudModeVal.textContent = modeStr;
                coreStatusTitle.textContent = tele.is_running ? `NIRA // ${modeStr}` : 'IDLE';
                rRuntimeState.textContent = tele.is_running ? 'LOOP_ACTIVE' : 'IDLE';
                rRuntimeState.className = tele.is_running ? 'r-val text-cyan' : 'r-val text-amber';
            }

            if (prgStateVal) {
                prgStateVal.textContent = tele.state_db_ok ? 'PRAGMA CHECK: OK' : 'PRAGMA VIOLATION';
                prgStateVal.className = tele.state_db_ok ? 'text-green' : 'text-red';
            }
            if (prgMemVal) {
                prgMemVal.textContent = tele.state_db_ok ? 'PRAGMA CHECK: OK' : 'PRAGMA VIOLATION';
                prgMemVal.className = tele.state_db_ok ? 'text-green' : 'text-red';
            }
        } catch (err) {
            console.error('Telemetry fetch failed:', err);
        }
    }

    // API: Audits
    async function fetchAudits() {
        try {
            const res = await fetch('/api/audits?limit=60');
            if (!res.ok) return;
            cachedAudits = await res.json();
            renderAuditsTable(cachedAudits);
            renderForensicTicker(cachedAudits.slice(-5).reverse());
        } catch (err) {
            console.error('Audits fetch failed:', err);
        }
    }

    // API: Recovery
    async function fetchRecovery() {
        try {
            const res = await fetch('/api/recovery');
            if (!res.ok) return;
            const rec = await res.json();
            renderRecoverySection(rec);
        } catch (err) {
            console.error('Recovery fetch failed:', err);
        }
    }

    // API: Evolution
    async function fetchEvolution() {
        try {
            const res = await fetch('/api/evolution');
            if (!res.ok) return;
            const ev = await res.json();
            renderEvolutionJournal(ev);
        } catch (err) {
            console.error('Evolution fetch failed:', err);
        }
    }

    // Render Dashboard State & Subsystems
    function renderDashboardState(data) {
        const health = data.health || {};
        const integrity = data.integrity || {};
        const pending = data.pending_approvals || [];
        const policies = data.policies || {};

        isEmergencyStopped = Boolean(health.emergency_stop_triggered);

        // Core & Killswitch Visual State
        if (isEmergencyStopped) {
            document.body.classList.add('state-emergency-stop');
            hudModeVal.textContent = 'STOPPED';
            hudModeVal.className = 'tag-val text-red';
            hudIntegrityVal.textContent = 'HALTED';
            hudIntegrityVal.className = 'tag-val text-red';

            coreStatusTitle.textContent = 'EMERGENCY DISARMED';
            coreStatusSubtitle.textContent = `CORD ENGAGED // ${health.stop_reason || 'MANUAL INTERVENE'}`;
            coreStatusSubtitle.className = 'core-intel-freq font-mono text-red';

            rHealthStatus.textContent = 'EMERGENCY_HALTED';
            rHealthStatus.className = 'r-val text-red';
            rHeartbeatGap.textContent = 'HALTED';
            rRuntimeState.textContent = 'LOCKED';
            rRuntimeState.className = 'r-val text-red';
        } else {
            document.body.classList.remove('state-emergency-stop');
            hudIntegrityVal.textContent = integrity.healthy ? 'VERIFIED' : 'TAMPERED';
            hudIntegrityVal.className = integrity.healthy ? 'tag-val text-green' : 'tag-val text-red';

            coreStatusSubtitle.textContent = 'NEURAL BUS 100% NOMINAL // ENFORCEMENT ACTIVE';
            coreStatusSubtitle.className = 'core-intel-freq font-mono';

            rHealthStatus.textContent = integrity.healthy ? 'OPTIMAL' : 'TAMPER_ALERT';
            rHealthStatus.className = integrity.healthy ? 'r-val text-green' : 'r-val text-red';
            rHeartbeatGap.textContent = '0.0s';
        }

        // Approvals Counters & Alerts
        const pendingCount = pending.length;
        rPendingCount.textContent = pendingCount;
        if (pendingCount > 0) {
            dockApprovalsBadge.classList.remove('hidden');
            dockApprovalsBadge.textContent = pendingCount;
            rPendingPreview.textContent = `${pending[0].tool_name} requires cryptographic confirmation`;
            pipApprovalPulse.classList.add('pulse-active');
        } else {
            dockApprovalsBadge.classList.add('hidden');
            rPendingPreview.textContent = 'No pending confirmations required.';
            pipApprovalPulse.classList.remove('pulse-active');
        }

        renderApprovalsWorkspace(pending);
        renderIntegrityViews(integrity);
        renderPolicyMatrix(policies);
    }

    // Render Approvals Console
    function renderApprovalsWorkspace(approvals) {
        if (!spatialApprovalsGrid) return;

        if (!approvals || approvals.length === 0) {
            spatialApprovalsGrid.innerHTML = `
                <div class="empty-telemetry font-mono" style="grid-column: 1 / -1; padding: 2.5rem; text-align: center; border: 1px dashed var(--border-line); border-radius: 6px; color: var(--text-muted);">
                    [AUTONOMOUS BOUNDARY INTACT] // No tool operations currently intercepted or awaiting confirmation.
                </div>
            `;
            return;
        }

        spatialApprovalsGrid.innerHTML = approvals.map(req => `
            <div class="clearance-manifest-card font-mono">
                <div class="manifest-head">
                    <span class="manifest-tool">${escapeHtml(req.tool_name)}</span>
                    <span class="risk-tag risk-sensitive">CONFIRMATION_REQUIRED</span>
                </div>
                <div class="manifest-reason">${escapeHtml(req.reason || 'Consequential operation intercepted by Policy Enforcement.')}</div>
                <pre class="manifest-payload">${escapeHtml(JSON.stringify(req.arguments || {}, null, 2))}</pre>
                <div class="manifest-actions">
                    <button class="btn-tactical btn-approve" data-id="${req.request_id}">APPROVE & EXECUTE</button>
                    <button class="btn-tactical btn-reject" data-id="${req.request_id}">REJECT</button>
                    <button class="btn-tactical btn-revoke" data-id="${req.request_id}">REVOKE</button>
                </div>
            </div>
        `).join('');

        spatialApprovalsGrid.querySelectorAll('.btn-approve').forEach(btn => {
            btn.addEventListener('click', () => resolveApproval(btn.dataset.id, true));
        });
        spatialApprovalsGrid.querySelectorAll('.btn-reject').forEach(btn => {
            btn.addEventListener('click', () => resolveApproval(btn.dataset.id, false));
        });
        spatialApprovalsGrid.querySelectorAll('.btn-revoke').forEach(btn => {
            btn.addEventListener('click', () => revokeApproval(btn.dataset.id));
        });
    }

    async function resolveApproval(requestId, approved) {
        try {
            const res = await fetch('/api/approvals/resolve', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ request_id: requestId, approved })
            });
            const data = await res.json();
            if (data.error) alert('Approval resolution rejected: ' + data.error);
            syncAll();
        } catch (err) {
            alert('Approval action failed: ' + err.message);
        }
    }

    async function revokeApproval(requestId) {
        try {
            const res = await fetch('/api/approvals/revoke', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ request_id: requestId })
            });
            const data = await res.json();
            if (data.error) alert('Revocation rejected: ' + data.error);
            syncAll();
        } catch (err) {
            alert('Revocation failed: ' + err.message);
        }
    }

    // Render Forensic Stream & Searchable Audit Log
    function renderForensicTicker(recentEvents) {
        if (!rStreamTicker) return;
        if (!recentEvents || recentEvents.length === 0) {
            rStreamTicker.innerHTML = '<div class="r-detail">Awaiting forensic stream arrival...</div>';
            return;
        }

        rStreamTicker.innerHTML = recentEvents.map(e => {
            const timeStr = new Date(e.timestamp * 1000).toLocaleTimeString();
            return `
                <div class="r-row" style="margin-bottom: 0.2rem;">
                    <span class="r-lbl">${timeStr}</span>
                    <span class="r-val text-cyan">${escapeHtml(e.event_type)}</span>
                </div>
            `;
        }).join('');
    }

    function renderAuditsTable(audits) {
        if (!spatialAuditTbody) return;
        const query = (spatialAuditSearch ? spatialAuditSearch.value : '').toLowerCase().trim();
        const filtered = audits.filter(entry => {
            if (!query) return true;
            return (
                (entry.event_type || '').toLowerCase().includes(query) ||
                (entry.component || '').toLowerCase().includes(query) ||
                (entry.risk_level || '').toLowerCase().includes(query) ||
                JSON.stringify(entry.data || {}).toLowerCase().includes(query)
            );
        });

        if (filtered.length === 0) {
            spatialAuditTbody.innerHTML = '<tr><td colspan="5" class="empty-telemetry font-mono" style="text-align: center; padding: 1.5rem;">No forensic records matching filter.</td></tr>';
            return;
        }

        spatialAuditTbody.innerHTML = filtered.map(e => {
            const timeStr = new Date(e.timestamp * 1000).toLocaleTimeString();
            const riskClass = `risk-${(e.risk_level || 'safe').toLowerCase()}`;
            return `
                <tr>
                    <td style="color:var(--text-muted);">${timeStr}</td>
                    <td class="text-cyan"><strong>${escapeHtml(e.event_type)}</strong></td>
                    <td>${escapeHtml(e.component)}</td>
                    <td><span class="risk-tag ${riskClass}">${escapeHtml(e.risk_level)}</span></td>
                    <td><pre style="max-width:540px; overflow-x:auto; color:#94a3b8; font-size:0.72rem;">${escapeHtml(JSON.stringify(e.data))}</pre></td>
                </tr>
            `;
        }).join('');
    }

    if (spatialAuditSearch) {
        spatialAuditSearch.addEventListener('input', () => renderAuditsTable(cachedAudits));
    }

    // Render Integrity Baseline Matrix
    function renderIntegrityViews(integrity) {
        if (!spatialIntegrityList) return;
        const checks = integrity.checks || {};
        const entries = Object.entries(checks);

        if (entries.length === 0) {
            spatialIntegrityList.innerHTML = '<div class="empty-telemetry">No baselines registered.</div>';
            return;
        }

        spatialIntegrityList.innerHTML = entries.map(([name, pass]) => `
            <div class="node-item">
                <div>
                    <span style="font-weight:700; color: #fff;">${escapeHtml(name)}</span>
                    <div style="font-size:0.7rem; color:${pass ? 'var(--green)' : 'var(--red)'};">
                        ${pass ? 'SHA-256 CHECKSUM VERIFIED' : 'TAMPER DETECTED / CHECKSUM MISMATCH'}
                    </div>
                </div>
                <span style="color:${pass ? 'var(--green)' : 'var(--red)'}; font-weight:800;">${pass ? 'LOCKED' : 'VIOLATION'}</span>
            </div>
        `).join('');
    }

    if (btnSpatialIntegrityScan) {
        btnSpatialIntegrityScan.addEventListener('click', async () => {
            btnSpatialIntegrityScan.innerHTML = '<span>RE-VERIFYING SHA-256 MATRIX...</span>';
            try {
                await fetch('/api/integrity/check', { method: 'POST' });
                await syncAll();
            } catch (err) {
                alert('Integrity scan trigger error: ' + err.message);
            } finally {
                btnSpatialIntegrityScan.innerHTML = '<span>INITIATE RE-VERIFICATION SCAN</span>';
            }
        });
    }

    // Render Self-Healing Recovery & Circuit Nodes
    function renderRecoverySection(rec) {
        if (spatialRecCoordinator) {
            spatialRecCoordinator.innerHTML = `
                <div class="subpanel-title">RECOVERY COORDINATOR METRICS</div>
                <div class="cluster-row"><span>MAX TRANSIENT RETRIES:</span><span class="text-cyan">${rec.max_retries}</span></div>
                <div class="cluster-row"><span>MAX REINITIALIZATIONS:</span><span class="text-cyan">${rec.max_reinitializations}</span></div>
                <div class="cluster-row"><span>ACTIVE RETRY COUNTERS:</span><span>${escapeHtml(JSON.stringify(rec.active_retry_counts || {}))}</span></div>
                <div class="cluster-row"><span>ACTIVE REINIT COUNTERS:</span><span>${escapeHtml(JSON.stringify(rec.active_reinit_counts || {}))}</span></div>
            `;
        }

        // Highlight active circuit stage
        const circuitNodes = document.querySelectorAll('.circuit-node');
        circuitNodes.forEach(node => node.classList.remove('active-stage'));

        const reports = rec.reports || [];
        if (reports.length > 0) {
            const latest = reports[reports.length - 1];
            // Step 7: Verify or Step 6: Execute
            const activeStep = latest.status === 'success' ? '7' : '8';
            const targetNode = document.querySelector(`.circuit-node[data-step="${activeStep}"]`);
            if (targetNode) targetNode.classList.add('active-stage');
        } else {
            // Default active verification node
            const defaultNode = document.querySelector('.circuit-node[data-step="7"]');
            if (defaultNode) defaultNode.classList.add('active-stage');
        }

        if (spatialRecReports) {
            if (reports.length === 0) {
                spatialRecReports.innerHTML = '<div class="subpanel-title">INCIDENT REPAIR LOG</div><div class="empty-telemetry">Zero software defect repairs recorded. Circuit nominal.</div>';
                return;
            }
            spatialRecReports.innerHTML = `
                <div class="subpanel-title">INCIDENT REPAIR LOG</div>
                ${reports.map(r => `
                    <div style="border-bottom: 1px solid rgba(255,255,255,0.04); padding: 0.5rem 0;">
                        <div class="text-cyan">${escapeHtml(r.component)} // ${escapeHtml(r.status)}</div>
                        <div style="font-size:0.72rem; color:var(--text-muted);">${escapeHtml(r.root_cause)}</div>
                    </div>
                `).join('')}
            `;
        }
    }

    // Render Evolution Mutation Journal
    function renderEvolutionJournal(entries) {
        if (!spatialEvolutionTbody) return;
        if (!entries || entries.length === 0) {
            spatialEvolutionTbody.innerHTML = '<tr><td colspan="5" class="empty-telemetry font-mono" style="text-align: center; padding: 1.5rem;">No experimental mutations staged in journal.</td></tr>';
            return;
        }

        spatialEvolutionTbody.innerHTML = entries.map(e => `
            <tr>
                <td class="text-cyan">${escapeHtml(e.experiment_id)}</td>
                <td>${escapeHtml(e.goal)}</td>
                <td><small>${escapeHtml((e.files_modified || []).join(', '))}</small></td>
                <td><span class="risk-tag ${e.security_approved ? 'risk-safe' : 'risk-critical'}">${e.security_approved ? 'AUTHORIZED' : 'SEALED'}</span></td>
                <td>${e.rolled_back ? '<span class="text-amber">ROLLED_BACK</span>' : (e.deployed ? '<span class="text-green">DEPLOYED</span>' : 'PENDING')}</td>
            </tr>
        `).join('');
    }

    // Database Atomic Backup Snapshot Trigger
    if (btnSpatialDbBackup) {
        btnSpatialDbBackup.addEventListener('click', async () => {
            btnSpatialDbBackup.innerHTML = '<span>EXECUTING ATOMIC BACKUP...</span>';
            try {
                const res = await fetch('/api/backup', { method: 'POST' });
                const data = await res.json();
                spatialBackupOutput.innerHTML = `
                    <div class="text-green" style="font-weight:700;">✔ ATOMIC PRAGMA SNAPSHOT COMPLETE</div>
                    <div style="font-size:0.72rem; color:#cbd5e1; margin-top:0.4rem;">State DB: ${escapeHtml(data.state_backup)}</div>
                    <div style="font-size:0.72rem; color:#cbd5e1;">Memory DB: ${escapeHtml(data.memory_backup)}</div>
                    <div style="font-size:0.7rem; color:var(--teal); margin-top:0.3rem;">Timestamp: ${new Date().toLocaleTimeString()}</div>
                `;
            } catch (err) {
                spatialBackupOutput.innerHTML = `<div class="text-red">Backup failed: ${err.message}</div>`;
            } finally {
                btnSpatialDbBackup.innerHTML = '<span>CREATE ATOMIC SNAPSHOT BACKUP</span>';
            }
        });
    }

    // Render Policy Matrix
    function renderPolicyMatrix(policies) {
        if (!spatialRiskRules || !spatialToolRules) return;
        const risk = policies.risk_policies || {};
        const tools = policies.tool_policies || {};

        spatialRiskRules.innerHTML = Object.entries(risk).map(([tier, action]) => `
            <div class="rule-item">
                <span class="text-cyan">${escapeHtml(tier.toUpperCase())}</span>
                <span class="risk-tag ${action === 'allow' ? 'risk-safe' : action === 'require_confirmation' ? 'risk-sensitive' : 'risk-critical'}">${escapeHtml(action)}</span>
            </div>
        `).join('');

        spatialToolRules.innerHTML = Object.entries(tools).map(([tool, action]) => `
            <div class="rule-item">
                <span>${escapeHtml(tool)}</span>
                <span class="risk-tag ${action === 'allow' ? 'risk-safe' : action === 'require_confirmation' ? 'risk-sensitive' : 'risk-critical'}">${escapeHtml(action)}</span>
            </div>
        `).join('');
    }

    // Contextual Directive Terminal (Chat & Query)
    async function transmitDirective() {
        if (!directiveInput) return;
        const msg = directiveInput.value.trim();
        if (!msg) return;

        directiveFeedbackLine.classList.remove('hidden');
        directiveFeedbackLine.textContent = `[TRANSMITTING TO NIRA CORE] > ${msg}...`;
        directiveFeedbackLine.style.borderColor = 'var(--cyan)';
        directiveFeedbackLine.style.color = 'var(--cyan)';

        try {
            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: msg })
            });
            const data = await res.json();
            if (data.error) {
                directiveFeedbackLine.textContent = `[REJECTED // ERROR]: ${data.error}`;
                directiveFeedbackLine.style.borderColor = 'var(--red)';
                directiveFeedbackLine.style.color = 'var(--red)';
            } else {
                directiveFeedbackLine.textContent = `[NIRA CORE // ACK]: ${data.response}`;
                directiveFeedbackLine.style.borderColor = 'var(--teal)';
                directiveFeedbackLine.style.color = 'var(--teal)';
                directiveInput.value = '';
                syncAll();
            }
        } catch (err) {
            directiveFeedbackLine.textContent = `[FAILED TO TRANSMIT]: ${err.message}`;
            directiveFeedbackLine.style.borderColor = 'var(--red)';
            directiveFeedbackLine.style.color = 'var(--red)';
        }
    }

    if (btnTransmitDirective) {
        btnTransmitDirective.addEventListener('click', transmitDirective);
    }
    if (directiveInput) {
        directiveInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') transmitDirective();
        });
    }

    // Tactical Emergency Stop Modal Handling
    if (btnTacticalKillswitch) {
        btnTacticalKillswitch.addEventListener('click', () => {
            tacticalKillswitchModal.classList.remove('hidden');
        });
    }
    if (btnAbortKillswitch) {
        btnAbortKillswitch.addEventListener('click', () => {
            tacticalKillswitchModal.classList.add('hidden');
        });
    }
    if (btnEngageKillswitch) {
        btnEngageKillswitch.addEventListener('click', async () => {
            const reason = (stopReasonTerminal ? stopReasonTerminal.value.trim() : '') || 'Tactical emergency stop cord engaged from UI';
            try {
                await fetch('/api/emergency-stop', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ reason })
                });
                tacticalKillswitchModal.classList.add('hidden');
                syncAll();
            } catch (err) {
                alert('Killswitch execution failed: ' + err.message);
            }
        });
    }

    if (btnTacticalSync) {
        btnTacticalSync.addEventListener('click', syncAll);
    }

    // Initialize Canvas & Real-time Poller
    initAmbientCanvas();
    syncAll();
    setInterval(syncAll, 2500);
});
