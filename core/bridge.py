from dataclasses import asdict
from typing import Any

from core.identity.identity import read_app_version
from core.nira import NiraCore


class NiraCoreBridge:
    def __init__(self, core: NiraCore | None = None):
        self.core = core or NiraCore()
        self.current_state = "idle"

    def start(self) -> None:
        self.core.start()

    def stop(self) -> None:
        self.current_state = "idle"
        self.core.stop()

    def process_command(self, user_prompt: str) -> dict:
        self.current_state = "thinking"

        try:
            response_text = self.core.chat(user_prompt)
            should_speak = getattr(self.core, "should_speak", lambda: True)()
            self.current_state = "speaking" if should_speak else "idle"

            return {
                "state": self.current_state,
                "response": response_text,
                "should_speak": should_speak,
            }

        except Exception as exc:
            self.current_state = "idle"

            return {
                "state": self.current_state,
                "response": f"Nira encountered an error: {exc}",
            }

    def execute_tool(
        self,
        tool_name: str,
        data: str | None = None,
        algorithm: str = "sha256",
    ) -> dict:
        arguments = {
            "data": data,
            "algorithm": algorithm,
        }

        result = self.core.tool_executor.execute(
            tool_name=tool_name,
            arguments=arguments,
        )

        return {
            "success": result.success,
            "result": (
                result.data.get("result", result.data)
                if result.success and isinstance(result.data, dict)
                else result.data if result.success else None
            ),
            "error": result.error,
        }

    def _run_stream(self, executor_fn) -> dict:
        self.current_state = "thinking"
        try:
            response_text = executor_fn()
            should_speak = getattr(self.core, "should_speak", lambda: True)()
            self.current_state = "speaking" if should_speak else "idle"
            return {
                "state": self.current_state,
                "response": response_text,
                "should_speak": should_speak,
            }
        except Exception as exc:
            self.current_state = "idle"
            return {
                "state": self.current_state,
                "response": f"Nira encountered an error: {exc}",
            }

    def process_command_stream(
        self,
        user_prompt: str,
        on_token,
    ) -> dict:
        return self._run_stream(
            lambda: self.core.chat_stream(user_prompt, on_token)
        )

    def process_voice_command_stream(
        self,
        transcript: str,
        on_token,
        audio: Any = None,
        sample_rate: int = 16000,
    ) -> dict:
        """Stream response tokens for a voice command with biometric speaker verification."""
        if hasattr(self.core, "process_voice_command_stream"):
            return self._run_stream(
                lambda: self.core.process_voice_command_stream(
                    transcript,
                    on_token,
                    audio=audio,
                    sample_rate=sample_rate,
                )
            )
        return self.process_command_stream(transcript, on_token)

    def get_conversation_history(self) -> list:
        if hasattr(self.core, "conversation") and self.core.conversation:
            return self.core.conversation.get_messages()
        return []

    def get_pending_approvals(self) -> list[dict]:
        requests = self.core.get_pending_approvals()

        return [
            {
                "request_id": request.request_id,
                "tool_name": request.tool_name,
                "arguments": request.arguments,
                "reason": request.reason,
                "status": request.status.value,
            }
            for request in requests
        ]

    def approve_action(self, request_id: str) -> dict:
        try:
            result = self.core.approve_action(request_id)

            is_plan_result = hasattr(
                result,
                "waiting_for_approval",
            )

            tool_result = (
                getattr(result, "last_result", None)
                if is_plan_result
                else result
            )

            success = getattr(result, "success", False)

            error = getattr(tool_result, "error", None)

            if not success and not error and is_plan_result:
                errors = getattr(result, "errors", [])
                error = (
                    "; ".join(errors)
                    if errors
                    else "Action did not complete."
                )

            return {
                "success": success,
                "message": getattr(tool_result, "message", ""),
                "error": error,
                "waiting_for_approval": getattr(
                    result,
                    "waiting_for_approval",
                    False,
                ),
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }

    def reject_action(self, request_id: str) -> dict:
        try:
            self.core.reject_action(request_id)

            return {
                "success": True,
                "message": "Action rejected.",
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }

    # --- Phase 15 Control Center Telemetry & Controls ---

    def _get_version_info(self) -> dict[str, str]:
        app_version = read_app_version()
        identity = getattr(self.core, "identity", None)
        id_version = getattr(identity, "version", app_version)
        return {
            "app_version": app_version,
            "identity_version": id_version,
        }

    def _get_tavily_status(self) -> dict[str, Any] | None:
        search_engine = getattr(self.core, "web_search_engine", None)
        providers = getattr(search_engine, "providers", None)
        if not providers:
            return None
        for provider in providers:
            tracker = getattr(provider, "tracker", None)
            if getattr(provider, "name", None) == "tavily" and tracker is not None:
                try:
                    data = tracker.load_data()
                    return {
                        "month": data.get("month", ""),
                        "used": int(data.get("used", 0)),
                        "limit": int(data.get("limit", tracker.default_limit)),
                        "remaining": tracker.get_remaining_credits(),
                    }
                except Exception:
                    return None
        return None

    @staticmethod
    def _serialize_memory(mem: Any) -> dict[str, Any]:
        created_at = getattr(mem, "created_at", None)
        return {
            "memory_id": getattr(mem, "memory_id", ""),
            "content": getattr(mem, "content", ""),
            "memory_type": getattr(mem, "memory_type", "general"),
            "importance": float(getattr(mem, "importance", 0.5)),
            "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at or ""),
        }

    def get_control_center_snapshot(self) -> dict[str, Any]:
        """Collect live telemetry, goals/plans, intelligence, security, and evolution state."""
        runtime = getattr(self.core, "runtime", None)
        state = getattr(self.core, "state", None)
        guardian = getattr(self.core, "guardian", None)
        versions_info = self._get_version_info()

        model_obj = getattr(self.core, "model", None)
        local_model = getattr(model_obj, "local_model", None)
        model_name = (
            getattr(local_model, "model_name", None)
            or getattr(model_obj, "model_name", "UNKNOWN")
        )
        model_mode = getattr(model_obj, "mode", "local")

        guardian_snap: dict[str, Any] = {}
        if hasattr(self.core, "guardian_status"):
            try:
                guardian_snap = self.core.guardian_status()
            except Exception:
                guardian_snap = {}

        internal_loop = getattr(runtime, "internal_loop", None)
        goals_mgr = getattr(runtime, "goals", None)
        goals_list: list[dict[str, Any]] = []
        if goals_mgr is not None and hasattr(goals_mgr, "list_goals"):
            for goal in reversed(goals_mgr.list_goals()):
                plan = getattr(goal, "active_plan", None)
                plan_data = None
                if plan is not None:
                    plan_data = {
                        "status": getattr(plan, "status", "pending"),
                        "steps": [
                            {
                                "step_id": getattr(step, "step_id", ""),
                                "description": getattr(step, "description", ""),
                                "status": getattr(step, "status", "pending"),
                                "approval_request_id": getattr(step, "approval_request_id", None),
                            }
                            for step in getattr(plan, "steps", [])
                        ],
                    }
                created_at = getattr(goal, "created_at", None)
                goals_list.append(
                    {
                        "goal_id": getattr(goal, "goal_id", ""),
                        "title": getattr(goal, "title", ""),
                        "description": getattr(goal, "description", ""),
                        "priority": int(getattr(goal, "priority", 5)),
                        "status": getattr(goal, "status", "pending"),
                        "progress": float(getattr(goal, "progress", 0.0)),
                        "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else "",
                        "plan": plan_data,
                    }
                )

        suggestions: list[dict[str, Any]] = []
        if getattr(self.core, "initiative_engine", None) is not None and hasattr(self.core, "get_pending_suggestions"):
            try:
                suggestions = [s.to_dict() for s in self.core.get_pending_suggestions()]
            except Exception:
                suggestions = []

        autonomy_level = "unknown"
        if hasattr(self.core, "get_autonomy_level"):
            try:
                autonomy_level = self.core.get_autonomy_level()
            except Exception:
                pass

        # Conversation / Memory / Knowledge / Workflows / Experience / Tavily
        session = getattr(getattr(self.core, "conversation", None), "active_session", None)
        messages = self.get_conversation_history()
        memories = []
        mem_mgr = getattr(self.core, "memory", None)
        if mem_mgr is not None and getattr(mem_mgr, "store", None) is not None:
            try:
                memories = [self._serialize_memory(m) for m in mem_mgr.store.list_memories(limit=25)]
            except Exception:
                memories = []

        knowledge_topics: list[str] = []
        kb = getattr(self.core, "knowledge_base", None)
        if kb is not None and hasattr(kb, "list_topics"):
            try:
                knowledge_topics = list(kb.list_topics())
            except Exception:
                pass

        workflows: list[dict[str, Any]] = []
        if hasattr(self.core, "list_workflows"):
            try:
                for wf in self.core.list_workflows():
                    workflows.append(
                        {
                            "workflow_id": getattr(wf, "workflow_id", ""),
                            "title": getattr(wf, "title", ""),
                            "description": getattr(wf, "description", ""),
                            "steps_count": len(getattr(wf, "steps", [])),
                            "trigger_phrases": list(getattr(wf, "trigger_phrases", [])),
                        }
                    )
            except Exception:
                pass

        experiences: list[dict[str, Any]] = []
        exp_journal = getattr(self.core, "experience_journal", None)
        if exp_journal is not None and hasattr(exp_journal, "list_entries"):
            try:
                for entry in exp_journal.list_entries(limit=15):
                    outcome = getattr(entry, "outcome", "")
                    experiences.append(
                        {
                            "entry_id": getattr(entry, "entry_id", ""),
                            "title": getattr(entry, "title", ""),
                            "outcome": outcome.value if hasattr(outcome, "value") else str(outcome),
                            "reflection_notes": getattr(entry, "reflection_notes", ""),
                            "timestamp": str(getattr(entry, "timestamp", "")),
                        }
                    )
            except Exception:
                pass

        # Security / Guardian / Perception
        sec_dashboard: dict[str, Any] = {}
        audits: list[dict[str, Any]] = []
        evo_journal: list[dict[str, Any]] = []
        ui_bridge = getattr(self.core, "ui_bridge", None)
        if ui_bridge is not None and guardian is not None:
            try:
                sec_dashboard = ui_bridge.get_security_dashboard()
                audits = ui_bridge.get_audit_records(limit=30)
                evo_journal = ui_bridge.get_evolution_journal()
            except Exception:
                pass

        perception = (
            self.core.perception_status()
            if hasattr(self.core, "perception_status")
            else {"screen": {"active": False}, "camera": {"active": False}}
        )

        # Evolution Engine
        evo_engine = getattr(self.core, "evolution_engine", None)
        evo_blocked = False
        evo_block_reason = ""
        evo_versions: list[dict[str, Any]] = []
        if evo_engine is not None:
            try:
                evo_blocked, evo_block_reason = evo_engine.is_blocked()
            except Exception:
                pass
            registry = getattr(evo_engine, "version_registry", None)
            if registry is not None and hasattr(registry, "list_versions"):
                try:
                    evo_versions = [asdict(v) for v in reversed(registry.list_versions())]
                except Exception:
                    pass

        return {
            "telemetry": {
                "app_version": versions_info["app_version"],
                "identity_version": versions_info["identity_version"],
                "ui_state": self.current_state,
                "mode": getattr(state, "mode", "idle") if state else "idle",
                "uptime": round(float(getattr(runtime, "uptime", 0.0) if runtime else 0.0), 1),
                "tick_count": int(getattr(runtime, "tick_count", 0) if runtime else 0),
                "is_running": bool(getattr(runtime, "is_running", False) if runtime else False),
                "cycle_count": int(getattr(internal_loop, "cycle_count", 0) if internal_loop else 0),
                "autonomy_level": autonomy_level,
                "interaction_mode": self.get_interaction_mode(),
                "model_name": str(model_name),
                "model_mode": str(model_mode),
                "safe_mode": bool(guardian_snap.get("safe_mode", getattr(guardian, "safe_mode", False))),
                "safe_mode_reason": str(
                    guardian_snap.get("safe_mode_reason", getattr(guardian, "safe_mode_reason", ""))
                ),
                "emergency_stop_triggered": bool(
                    guardian_snap.get(
                        "emergency_stop_triggered",
                        getattr(guardian, "emergency_stop_triggered", False),
                    )
                ),
                "stop_reason": str(
                    guardian_snap.get("stop_reason", getattr(guardian, "stop_reason", ""))
                ),
                "is_healthy": bool(guardian_snap.get("is_healthy", getattr(guardian, "is_healthy", True))),
                "seconds_since_heartbeat": guardian_snap.get("seconds_since_heartbeat"),
            },
            "goals": goals_list,
            "last_action_feedback": getattr(internal_loop, "last_action_feedback", None),
            "pending_suggestions": suggestions,
            "intelligence": {
                "conversation": {
                    "topic": getattr(session, "current_topic", None) if session else None,
                    "focus": getattr(session, "current_focus", None) if session else None,
                    "message_count": len(messages),
                },
                "memories": memories,
                "knowledge_topics": knowledge_topics,
                "workflows": workflows,
                "experiences": experiences,
                "tavily": self._get_tavily_status(),
            },
            "security": {
                "dashboard": sec_dashboard,
                "perception": perception,
                "voice_identity": (
                    self.core.voice_identity_status()
                    if hasattr(self.core, "voice_identity_status")
                    else {}
                ),
                "windows_hello_available": bool(
                    getattr(getattr(self.core, "windows_hello", None), "is_available", lambda: False)()
                ),
                "os_watchdog": self.get_os_watchdog_status(),
                "audits": audits,
                "pending_approvals": self.get_pending_approvals(),
            },
            "evolution": {
                "blocked": evo_blocked,
                "block_reason": evo_block_reason,
                "versions": evo_versions,
                "journal": evo_journal,
            },
        }

    def search_memories(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        mem_mgr = getattr(self.core, "memory", None)
        if mem_mgr is None:
            return []
        clean = (query or "").strip()
        try:
            if not clean:
                return [self._serialize_memory(m) for m in mem_mgr.store.list_memories(limit=limit)]
            return [self._serialize_memory(m) for m in mem_mgr.search(clean, limit=limit)]
        except Exception:
            return []

    def cancel_goal(self, goal_id: str) -> dict[str, Any]:
        goals = getattr(getattr(self.core, "runtime", None), "goals", None)
        if goals is None:
            return {"success": False, "error": "GoalManager unavailable."}
        try:
            goals.cancel_goal(goal_id)
            return {"success": True, "message": f"Goal {goal_id} cancelled."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def set_autonomy_level(self, level: str) -> dict[str, Any]:
        guardian = getattr(self.core, "guardian", None)
        if guardian is not None and guardian.safe_mode and str(level).strip().lower() != "manual":
            return {"success": False, "error": "Safe Mode is active; autonomy level is locked to manual."}
        try:
            changed = self.core.set_autonomy_level(level, authenticated=True)
            if not changed:
                return {"success": False, "error": f"Failed to set autonomy level '{level}'."}
            return {"success": True, "message": f"Autonomy level set to {level}."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def accept_suggestion(self, suggestion_id: str) -> dict[str, Any]:
        if getattr(self.core, "initiative_engine", None) is None:
            return {"success": False, "error": "Initiative engine disabled in Safe Mode."}
        try:
            res = self.core.accept_suggestion(suggestion_id)
            return {"success": res is not None, "message": "Suggestion accepted." if res else "Suggestion not found."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def dismiss_suggestion(self, suggestion_id: str) -> dict[str, Any]:
        if getattr(self.core, "initiative_engine", None) is None:
            return {"success": False, "error": "Initiative engine disabled in Safe Mode."}
        try:
            ok = self.core.dismiss_suggestion(suggestion_id)
            return {"success": bool(ok), "message": "Suggestion dismissed." if ok else "Suggestion not found."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def toggle_safe_mode(
        self,
        enabled: bool,
        reason: str = "User toggled Safe Mode from Control Center.",
    ) -> dict[str, Any]:
        guardian = getattr(self.core, "guardian", None)
        if guardian is None:
            return {"success": False, "error": "Guardian unavailable."}
        try:
            if enabled:
                guardian.enter_safe_mode(reason)
                if hasattr(self.core, "set_autonomy_level"):
                    self.core.set_autonomy_level("manual", authenticated=True)
                return {"success": True, "message": "Safe Mode enabled."}
            guardian.exit_safe_mode()
            return {"success": True, "message": "Safe Mode disabled."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def trigger_emergency_stop(self, reason: str = "Triggered from Control Center") -> dict[str, Any]:
        try:
            self.core.emergency_stop(reason)
            self.current_state = "locked"
            return {"success": True, "message": "Emergency Stop triggered."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def request_perception_access(
        self,
        modality: str,
        duration_seconds: int = 300,
        reason: str = "Requested from Control Center",
    ) -> dict[str, Any]:
        """Request temporary screen/camera access through ToolExecutor so policy/approval rules apply."""
        executor = getattr(self.core, "tool_executor", None)
        if executor is None:
            return {"success": False, "error": "ToolExecutor unavailable."}
        result = executor.execute(
            tool_name="perception.grant_access",
            arguments={
                "modality": modality,
                "duration_seconds": int(duration_seconds),
                "reason": reason,
            },
        )
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "success": bool(result.success),
            "waiting_for_approval": data.get("authorization_status") == "require_approval",
            "approval_request_id": data.get("approval_request_id"),
            "message": result.message or "",
            "error": result.error,
        }

    def revoke_perception_access(self, modality: str = "all") -> dict[str, Any]:
        """Revoke perception access immediately through ToolExecutor."""
        executor = getattr(self.core, "tool_executor", None)
        if executor is None:
            return {"success": False, "error": "ToolExecutor unavailable."}
        result = executor.execute(
            tool_name="perception.revoke_access",
            arguments={"modality": modality},
        )
        return {
            "success": bool(result.success),
            "message": result.message or "",
            "error": result.error,
        }

    def trigger_database_backup(self) -> dict[str, Any]:
        try:
            return self.core.ui_bridge.trigger_database_backup()
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def run_workflow(self, identifier: str) -> dict[str, Any]:
        try:
            res = self.core.run_workflow(identifier)
            if res is None:
                return {"success": False, "error": f"Workflow '{identifier}' not found."}
            return {
                "success": bool(getattr(res, "success", True)),
                "message": f"Workflow '{identifier}' finished.",
                "error": getattr(res, "error", None),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}


    def rollback_evolution_version(self, version_or_experiment_id: str) -> dict[str, Any]:
        evo = getattr(self.core, "evolution_engine", None)
        if evo is None:
            return {"success": False, "error": "EvolutionEngine unavailable."}
        blocked, reason = evo.is_blocked()
        if blocked:
            return {"success": False, "error": reason}
        try:
            ok = evo.rollback_version(version_or_experiment_id)
            return {
                "success": bool(ok),
                "message": (
                    f"Rolled back evolution '{version_or_experiment_id}'."
                    if ok
                    else f"Unable to roll back '{version_or_experiment_id}'."
                ),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def unlock_voice_pin_fallback(self, pin: str) -> dict[str, Any]:
        """Unlock protected voice actions via master PIN fallback."""
        if not hasattr(self.core, "unlock_voice_pin_fallback"):
            return {"success": False, "error": "Voice PIN fallback unavailable."}
        try:
            ok = self.core.unlock_voice_pin_fallback(pin)
            if ok:
                return {"success": True, "message": "Voice session unlocked via PIN fallback."}
            return {"success": False, "error": "Invalid PIN or vault PIN not initialized."}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def clear_speaker_voice(self) -> dict[str, Any]:
        """Clear enrolled biometric speaker profile."""
        if not hasattr(self.core, "clear_speaker_voice"):
            return {"success": False, "error": "Speaker verifier unavailable."}
        try:
            removed = self.core.clear_speaker_voice()
            return {
                "success": True,
                "message": "Speaker voice profile cleared." if removed else "No voice profile was enrolled.",
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def set_interaction_mode(self, mode: str) -> dict[str, Any]:
        """Switch Nira's multimodal interaction mode (normal, silent, voice, dnd, private)."""
        if not hasattr(self.core, "set_interaction_mode"):
            return {"success": False, "error": "Interaction mode control unavailable."}
        ok = self.core.set_interaction_mode(mode)
        if ok:
            return {
                "success": True,
                "mode": self.core.get_interaction_mode(),
                "should_speak": self.core.should_speak(),
            }
        return {"success": False, "error": f"Unsupported interaction mode: {mode}"}

    def get_interaction_mode(self) -> str:
        """Return active interaction mode."""
        if hasattr(self.core, "get_interaction_mode"):
            return self.core.get_interaction_mode()
        return "normal"

    def authenticate_windows_hello(self) -> dict[str, Any]:
        """Trigger Windows Hello fallback authentication."""
        if not hasattr(self.core, "authenticate_with_windows_hello"):
            return {"success": False, "error": "Windows Hello fallback unavailable."}
        return self.core.authenticate_with_windows_hello()

    def get_os_watchdog_status(self) -> dict[str, Any]:
        """Return Guardian OS watchdog registration command and status preview."""
        if not hasattr(self.core, "os_watchdog_status"):
            return {"available": False}
        return self.core.os_watchdog_status()

