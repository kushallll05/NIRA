# NIRA Product Requirements Document (PRD)

**Product:** NIRA\
**Version:** 1.0\
**Document status:** Working product specification\
**Last updated:** 3 November 2026\
**Platform:** Windows desktop\
**Primary interaction:** Text and voice

------------------------------------------------------------------------

## 1. Product overview

NIRA is a local-first desktop AI assistant designed to help a user
interact with their computer through natural language and voice.

NIRA combines a conversational language model with planning, tool
selection, controlled execution, browser automation, memory, and a
desktop interface. It should understand a request, decide whether it
needs an action, plan the work, request approval when required, execute
through registered tools, verify the outcome, and report what happened.

The product should feel like a responsive desktop assistant rather than
a chatbot inside a conventional messaging window.

## 2. Product vision

Build a dependable personal desktop assistant that:

-   Understands natural-language and voice commands.
-   Answers general questions through a local language model.
-   Performs supported desktop and browser tasks through registered
    tools.
-   Explains what it did and reports failures honestly.
-   Requests approval before actions that require user authorization.
-   Maintains useful conversational and task context.
-   Keeps the user in control of microphone access, screen access, and
    consequential actions.

## 3. Goals

### 3.1 Primary goals

1.  Provide a persistent Windows desktop assistant.
2.  Support text-based conversation and voice interaction.
3.  Use a local Ollama model as the default inference provider.
4.  Route user requests to conversation or action workflows.
5.  Plan multi-step tasks and execute them through registered tools.
6.  Verify tool outcomes before reporting success.
7.  Enforce authorization and approval policies.
8.  Keep the graphical interface responsive during model generation and
    tool execution.
9.  Preserve relevant state and memory across sessions.

### 3.2 Secondary goals

-   Support optional external model providers.
-   Support browser navigation, search, tab management, and common
    browser interactions.
-   Provide spoken responses through text-to-speech.
-   Support speech recognition for voice commands.
-   Provide a minimal futuristic desktop interface with a voice orb and
    chat panel.
-   Support recovery and replanning when an action fails.

## 4. Non-goals

The initial release does not aim to:

-   Operate as an unrestricted autonomous agent.
-   Execute arbitrary shell commands without authorization.
-   Bypass website security, operating-system permissions, or
    application safeguards.
-   Access the screen or microphone without the required user
    permission.
-   Guarantee successful automation on every website or third-party
    application.
-   Replace a full operating system assistant.
-   Provide financial, medical, legal, or other regulated decisions as
    an authority.
-   Require a paid external AI API for normal local operation.

## 5. Target users and use cases

### Primary user

A Windows desktop user who wants to control common computer tasks
through natural language or voice.

### Core use cases

  -----------------------------------------------------------------------
  ID                      Use case                Expected outcome
  ----------------------- ----------------------- -----------------------
  UC-01                   Ask a general question  NIRA responds
                                                  conversationally.

  UC-02                   Open a website          NIRA navigates the
                                                  browser to the
                                                  requested destination
                                                  and verifies the page.

  UC-03                   Search the web          NIRA submits the
                                                  requested query through
                                                  the browser search
                                                  workflow.

  UC-04                   Use voice input         NIRA transcribes the
                                                  user's command and
                                                  routes it through the
                                                  same command pipeline.

  UC-05                   Hear a response         NIRA speaks its
                                                  response through the
                                                  configured TTS engine.

  UC-06                   Request a controlled    NIRA checks
                          action                  authorization and asks
                                                  for approval when
                                                  required.

  UC-07                   Execute a multi-step    NIRA plans, executes,
                          task                    tracks, and reports
                                                  each relevant step.

  UC-08                   Recover from a failed   NIRA reports the
                          step                    failure and follows an
                                                  allowed recovery or
                                                  replanning path.

  UC-09                   Continue a conversation NIRA uses relevant
                                                  conversation context
                                                  and stored memory.

  UC-10                   Inspect pending         The user reviews and
                          approvals               approves or rejects an
                                                  action.
  -----------------------------------------------------------------------

## 6. Functional requirements

Priority definitions:

-   **P0:** Required for a usable 1.0 release.
-   **P1:** Important, but not required for the first usable release.
-   **P2:** Future enhancement.

### 6.1 Conversation and intent understanding

  ---------------------------------------------------------------------------------------
  ID                Priority          Requirement       Acceptance criteria
  ----------------- ----------------- ----------------- ---------------------------------
  FR-001            P0                Accept text       A submitted message reaches the
                                      commands through  core and produces a response.
                                      the desktop chat  
                                      interface.        

  FR-002            P0                Classify requests General questions do not create
                                      as conversation   autonomous goals. Supported
                                      or action         action requests create goals.
                                      requests.         

  FR-003            P0                Normalize common  Inputs such as
                                      command prefixes  `- Search for Python tutorials`
                                      and leading       are classified correctly.
                                      punctuation.      

  FR-004            P0                Preserve the      The action workflow receives the
                                      user's original   correct target and intent.
                                      request and       
                                      target.           

  FR-005            P0                Avoid claiming an A response never reports success
                                      action occurred   solely because a plan was
                                      before verified   created.
                                      execution.        

  FR-006            P1                Support compound  NIRA identifies separate
                                      commands.         requested actions, executes them
                                                        in order, and reports each
                                                        outcome.
  ---------------------------------------------------------------------------------------

### 6.2 Model management

  -----------------------------------------------------------------------
  ID                Priority          Requirement       Acceptance
                                                        criteria
  ----------------- ----------------- ----------------- -----------------
  FR-010            P0                Use Ollama as the NIRA starts with
                                      default local     the configured
                                      model provider.   local model when
                                                        Ollama is
                                                        available.

  FR-011            P0                Route model       Core components
                                      requests through  do not
                                      ModelManager.     independently
                                                        instantiate model
                                                        providers.

  FR-012            P1                Support optional  External
                                      external model    inference is
                                      providers.        available only
                                                        when configured.

  FR-013            P1                Support           Model failures
                                      configured        follow the
                                      fallback          configured
                                      behaviour.        fallback policy
                                                        and return a
                                                        clear error if no
                                                        provider is
                                                        available.
  -----------------------------------------------------------------------

The current project has used Dolphin 3 through Ollama as its default
model. The actual model identifier must come from the active project
configuration.

### 6.3 Planning and autonomous execution

  -----------------------------------------------------------------------------
  ID                Priority          Requirement       Acceptance criteria
  ----------------- ----------------- ----------------- -----------------------
  FR-020            P0                Create structured A valid plan contains
                                      plans for action  ordered, non-empty
                                      goals.            steps.

  FR-021            P0                Validate          Invalid JSON, empty
                                      model-generated   steps, oversized steps,
                                      plans.            and excessive step
                                                        counts are rejected.

  FR-022            P0                Resolve plan      Every executable action
                                      steps to          maps to a tool in
                                      registered tools. ToolRegistry.

  FR-023            P0                Execute steps     Each step receives a
                                      through           tracked status and
                                      PlanExecutor and  execution result.
                                      ActionRunner.     

  FR-024            P0                Verify execution  A step is completed
                                      results.          only when the tool
                                                        reports success and
                                                        verified execution.

  FR-025            P0                Track goal and    Pending, running,
                                      plan status.      waiting-for-approval,
                                                        completed, and failed
                                                        states are represented
                                                        consistently.

  FR-026            P0                Handle approval   An action requiring
                                      pauses.           approval pauses safely
                                                        and resumes only after
                                                        approval.

  FR-027            P0                Report partial    Completed steps are
                                      completion        distinguished from
                                      accurately.       failed or pending
                                                        steps.

  FR-028            P1                Recover from      Evaluation and recovery
                                      eligible          components decide
                                      failures.         whether to retry,
                                                        replan, or stop.

  FR-029            P1                Avoid redundant   Simple website-opening
                                      steps.            requests do not
                                                        generate unnecessary
                                                        app-icon clicks or
                                                        unrelated navigation.
  -----------------------------------------------------------------------------

### 6.4 Browser automation

  -----------------------------------------------------------------------------------------------------
  ID                Priority          Requirement            Acceptance criteria
  ----------------- ----------------- ---------------------- ------------------------------------------
  FR-030            P0                Open supported HTTP    Browser navigation returns verified page
                                      and HTTPS URLs.        information.

  FR-031            P0                Search the web using a The requested query reaches the search
                                      browser tool.          tool without losing its text.

  FR-032            P0                Route known website    `Open YouTube` resolves to the registered
                                      requests               browser navigation tool with a valid
                                      deterministically      destination.
                                      where appropriate.     

  FR-033            P0                Support repeated       Opening the same destination twice
                                      navigation requests.   succeeds or safely reuses the existing
                                                             page.

  FR-034            P0                Track active browser   Browser operations use the current valid
                                      pages and tabs.        page and return accurate tab information.

  FR-035            P0                Handle browser         Navigation or search failures produce a
                                      failures honestly.     failure result, not a success response.

  FR-036            P1                Support common browser Registered tools support actions such as
                                      interactions.          click, type, key press, scroll, back,
                                                             forward, and tab management.

  FR-037            P1                Support                A request such as
                                      destination-specific   `Search for Python tutorials on YouTube`
                                      searches.              uses YouTube search rather than an
                                                             unrelated destination.
  -----------------------------------------------------------------------------------------------------

Browser automation must use the existing BrowserController and
registered browser tools. Do not create a second browser lifecycle or
bypass ToolExecutor.

### 6.5 Authorization and approvals

  -----------------------------------------------------------------------------
  ID                Priority          Requirement             Acceptance
                                                              criteria
  ----------------- ----------------- ----------------------- -----------------
  FR-040            P0                Apply authorization     Every action
                                      policies to tool        passes through
                                      execution.              the configured
                                                              authorization
                                                              layer.

  FR-041            P0                Support allow,          Policy decisions
                                      require-confirmation,   determine whether
                                      and deny policies.      execution
                                                              proceeds, pauses,
                                                              or stops.

  FR-042            P0                Present pending         The user sees the
                                      approvals in the UI.    pending action
                                                              and has
                                                              approve/reject
                                                              controls.

  FR-043            P0                Resume approved actions Approval resumes
                                      safely.                 the associated
                                                              action or plan
                                                              without bypassing
                                                              checks.

  FR-044            P0                Reject denied actions.  A denied action
                                                              does not execute.

  FR-045            P0                Preserve approval state Approval requests
                                      and identifiers.        map to the
                                                              correct plan step
                                                              and goal.
  -----------------------------------------------------------------------------

### 6.6 Voice interaction

  -----------------------------------------------------------------------
  ID                Priority          Requirement       Acceptance
                                                        criteria
  ----------------- ----------------- ----------------- -----------------
  FR-050            P0                Support           Recognized speech
                                      speech-to-text    enters the same
                                      input.            intent and
                                                        command pipeline
                                                        as typed text.

  FR-051            P0                Support           NIRA speaks the
                                      text-to-speech    final response
                                      output.           through the
                                                        configured voice
                                                        engine.

  FR-052            P0                Keep voice        Audio processing
                                      processing off    does not freeze
                                      the UI thread.    the desktop
                                                        interface.

  FR-053            P1                Stream speech     Speech begins
                                      output in chunks. before the
                                                        complete response
                                                        finishes when
                                                        streaming is
                                                        supported.

  FR-054            P1                Keep spoken text  UI-only
                                      readable.         formatting and
                                                        unsupported
                                                        symbols do not
                                                        produce confusing
                                                        speech.

  FR-055            P1                Provide a clear   The interface
                                      voice activity    distinguishes
                                      indicator.        relevant
                                                        listening,
                                                        thinking, and
                                                        speaking states.
  -----------------------------------------------------------------------

The current project has used Faster-Whisper for speech recognition and
Edge TTS with the Emma voice. Keep active voice configuration in the
project source as the authority.

### 6.7 Desktop UI

  -----------------------------------------------------------------------
  ID                Priority          Requirement       Acceptance
                                                        criteria
  ----------------- ----------------- ----------------- -----------------
  FR-060            P0                Provide a PyQt6   NIRA starts as a
                                      desktop           desktop
                                      interface.        application.

  FR-061            P0                Provide a chat    Users submit
                                      interface.        commands and read
                                                        responses.

  FR-062            P0                Keep the UI       Long-running work
                                      responsive during runs outside the
                                      model generation. main Qt thread.

  FR-063            P0                Display execution Users can
                                      and approval      distinguish
                                      status.           thinking,
                                                        execution,
                                                        approval,
                                                        success, and
                                                        failure.

  FR-064            P1                Provide the       The orb reflects
                                      floating orb      the assistant's
                                      interface.        current state.

  FR-065            P1                Preserve the      Bug fixes do not
                                      established       unintentionally
                                      visual design.    change the orb,
                                                        chat layout, or
                                                        visual theme.
  -----------------------------------------------------------------------

### 6.8 Memory and persistence

  -----------------------------------------------------------------------
  ID                Priority          Requirement       Acceptance
                                                        criteria
  ----------------- ----------------- ----------------- -----------------
  FR-070            P0                Persist required  Supported state
                                      application       survives
                                      state.            application
                                                        restarts.

  FR-071            P1                Store useful      Relevant
                                      conversational    information is
                                      memory.           available to
                                                        later
                                                        conversations
                                                        under configured
                                                        memory rules.

  FR-072            P0                Handle database   Persistence
                                      errors safely.    failures do not
                                                        silently corrupt
                                                        state or crash
                                                        unrelated
                                                        workflows.
  -----------------------------------------------------------------------

## 7. Non-functional requirements

  -----------------------------------------------------------------------
  ID                      Area                    Requirement
  ----------------------- ----------------------- -----------------------
  NFR-001                 Responsiveness          Model generation,
                                                  browser work, and audio
                                                  processing must not
                                                  block the Qt main
                                                  thread.

  NFR-002                 Reliability             Tool and plan failures
                                                  must produce explicit
                                                  statuses and useful
                                                  error details.

  NFR-003                 Security                All tool execution must
                                                  pass through
                                                  authorization and
                                                  approval controls.

  NFR-004                 Verification            NIRA must distinguish
                                                  planned, attempted,
                                                  successful, and
                                                  verified actions.

  NFR-005                 Privacy                 Local inference should
                                                  remain the default.
                                                  External providers must
                                                  be optional and
                                                  explicitly configured.

  NFR-006                 Maintainability         Components should
                                                  retain clear
                                                  responsibilities and
                                                  stable interfaces.

  NFR-007                 Testability             Core logic must support
                                                  unit tests with fake
                                                  models, tools, and
                                                  browser controllers.

  NFR-008                 Recovery                A failed goal must not
                                                  corrupt the state of a
                                                  later independent goal.

  NFR-009                 Compatibility           The initial target is
                                                  the existing Windows
                                                  and Python environment
                                                  used by the project.
  -----------------------------------------------------------------------

## 8. Technical architecture

The current architecture separates the desktop interface, core
orchestration, cognition, autonomy, tools, security, voice, and
persistence.

### 8.1 High-level flow

``` text
User input
   |
   v
PyQt6 Desktop UI / Voice Controller
   |
   v
NiraCoreBridge
   |
   v
NiraCore
   |
   +--> CognitiveEngine
   |       |
   |       +--> Intent understanding
   |       +--> ModelManager
   |       +--> Conversation and memory
   |
   +--> GoalManager
           |
           v
       NiraRuntime
           |
           v
       NiraInternalLoop
           |
           +--> ObservationEngine
           +--> DecisionEngine
           +--> PlanningEngine
           +--> ActionResolver
           +--> PlanExecutor
           +--> ActionRunner
           +--> ToolExecutor
           +--> EvaluationEngine
           +--> RecoveryEngine
                   |
                   v
               ToolRegistry
                   |
                   +--> Browser tools
                   +--> Other registered tools
                   |
                   v
               AuthorizationEngine
                   |
                   +--> ApprovalManager
                   |
                   v
               Verified tool result
                   |
                   v
               Execution events
                   |
                   v
               NiraCore / UI response
```

### 8.2 Architectural rules

-   NiraCore coordinates application services.
-   NiraCoreBridge connects the UI to NiraCore.
-   CognitiveEngine handles conversation and intent understanding.
-   ModelManager selects the configured model provider.
-   GoalManager tracks autonomous goals.
-   PlanningEngine creates validated plans.
-   ActionResolver maps plan steps to registered actions.
-   PlanExecutor coordinates plan execution.
-   ActionRunner resolves and runs individual steps.
-   ToolExecutor enforces execution and authorization rules.
-   ToolRegistry is the source of registered tools.
-   AuthorizationEngine and ApprovalManager control restricted actions.
-   NiraInternalLoop coordinates observation, planning, execution,
    evaluation, and recovery.
-   EventBus communicates application events.
-   UI workers keep long-running operations outside the Qt main thread.

## 9. Core execution lifecycle

Every action request should follow this lifecycle:

1.  Receive the user's request.
2.  Normalize input without changing its meaning.
3.  Classify the request.
4.  Create a goal when an action is required.
5.  Generate and validate a plan.
6.  Resolve each step to a registered tool.
7.  Check authorization.
8.  Request approval when required.
9.  Execute the approved action.
10. Verify the tool result.
11. Update plan and goal status.
12. Evaluate failures and recover when allowed.
13. Publish execution status.
14. Respond with the verified outcome.

A timeout must be reported as an unknown or still-running outcome. It
must not be converted into success or an unsupported failure claim.

## 10. User experience requirements

### 10.1 Assistant states

The UI should communicate the following states:

-   Idle
-   Listening
-   Thinking
-   Executing
-   Waiting for approval
-   Speaking
-   Completed
-   Failed

### 10.2 Response rules

-   Confirm successful actions only after verified execution.
-   State when an action failed.
-   Identify approval requirements clearly.
-   Distinguish partial completion from total completion.
-   Do not invent search results or claim a browser action occurred
    without evidence.
-   Keep the spoken response consistent with the displayed response.

## 11. Testing and quality assurance

### 11.1 Unit tests

Test individual components using fake models and tools.

Required coverage includes:

-   Intent classification and normalization.
-   Plan JSON parsing and validation.
-   Tool selection and action resolution.
-   Tool registration checks.
-   Action execution and verification.
-   Authorization decisions.
-   Approval and rejection flows.
-   Goal lifecycle.
-   Event publication and handling.
-   Timeout handling.
-   Memory and persistence behaviour.

### 11.2 Integration tests

Test connected components without launching unnecessary external
services.

Required workflows:

1.  General conversation.
2.  Open a website.
3.  Search the web.
4.  Repeat the same browser command.
5.  Navigate between two websites.
6.  Execute a multi-step plan.
7.  Pause for approval and resume.
8.  Recover from a failed step.
9.  Process a voice-transcribed command.
10. Stream a response through the desktop bridge.

### 11.3 Manual acceptance tests

  ------------------------------------------------------------------------------------------
  Test                    Action                                     Expected result
  ----------------------- ------------------------------------------ -----------------------
  AT-001                  Start NIRA                                 Desktop UI starts and
                                                                     local model status is
                                                                     shown.

  AT-002                  Ask a general question                     NIRA answers without
                                                                     creating an unnecessary
                                                                     action goal.

  AT-003                  Say `Open YouTube`                         Browser opens YouTube
                                                                     and NIRA reports
                                                                     verified success.

  AT-004                  Say `Open YouTube` again                   The repeated request
                                                                     succeeds or safely
                                                                     reuses the existing
                                                                     page.

  AT-005                  Say `Open Google`                          Browser navigates to
                                                                     Google.

  AT-006                  Say `Search for Python tutorials`          Browser performs the
                                                                     requested search.

  AT-007                  Say                                        YouTube receives the
                          `Search for Python tutorials on YouTube`   search query.

  AT-008                  Request an approval-controlled action      NIRA pauses and asks
                                                                     for approval.

  AT-009                  Reject a pending action                    The action does not
                                                                     execute.

  AT-010                  Trigger a failed action                    NIRA reports the actual
                                                                     failure.

  AT-011                  Speak a command                            NIRA transcribes and
                                                                     processes it.

  AT-012                  Receive a response                         Emma speaks the
                                                                     response without
                                                                     freezing the UI.
  ------------------------------------------------------------------------------------------

## 12. Current implementation status

This section records known project status from the development history.
It is not a claim that every feature has passed live acceptance testing.

### Implemented or present in the architecture

-   PyQt6 desktop application and chat interface.
-   Floating orb interface.
-   Ollama model integration and ModelManager.
-   CognitiveEngine and intent classification.
-   EventBus and application state management.
-   GoalManager and autonomous runtime.
-   PlanningEngine and plan validation.
-   ActionResolver, ActionRunner, and PlanExecutor.
-   ToolRegistry and ToolExecutor.
-   Browser automation tools using Playwright.
-   AuthorizationEngine and ApprovalManager.
-   Evaluation and recovery components.
-   SQLite-based persistence and memory infrastructure.
-   Speech recognition and text-to-speech integration.
-   Streaming response support.
-   Execution-aware chat response work.

### Known issues requiring acceptance testing

1.  Repeated `Open YouTube` commands have produced inconsistent results.
2.  Some planner-generated browser instructions fail during action
    resolution.
3.  Search requests have sometimes routed to an unrelated website.
4.  Compound commands have not consistently executed as separate
    actions.
5.  Some requests have timed out without a verified execution result.
6.  A successful initial browser action has sometimes been followed by a
    failed redundant step.

The development history includes a test report of 260 passing tests from
the coding agent. Earlier project reports recorded 237 passing tests.
The active repository test suite must be run to establish the current
baseline. Passing unit tests do not replace the manual browser
acceptance tests above.

## 13. Release criteria for NIRA 1.0

NIRA 1.0 is ready for release when:

-   All P0 requirements are implemented.
-   The complete automated test suite passes.
-   Repeated browser navigation works in live testing.
-   Browser search routes to the requested destination.
-   Verified execution results reach the chat response.
-   Approval-required actions preserve the approval workflow.
-   Normal conversation remains responsive.
-   Voice input and output work without freezing the UI.
-   No known critical security or data-integrity issue remains.
-   The manual acceptance tests pass.

## 14. Future roadmap

Potential work after the stable 1.0 release:

-   More desktop application integrations.
-   Better compound-command decomposition.
-   More robust website-specific browser workflows.
-   User-controlled screen observation.
-   Expanded memory retrieval and context management.
-   Improved task recovery and progress reporting.
-   Configurable voice and interface preferences.
-   Additional local model options.
-   More comprehensive diagnostics and observability.

Future work must preserve the authorization model and existing stable
workflows.

## 15. Product success measures

Track these measures during testing:

  -----------------------------------------------------------------------
  Metric                              Measurement
  ----------------------------------- -----------------------------------
  Action success rate                 Verified successful actions divided
                                      by attempted actions.

  False success rate                  Actions reported successful without
                                      verified completion. Target: 0%.

  False failure rate                  Goals reported failed despite
                                      verified completion of the
                                      requested outcome.

  Repeated-command reliability        Success rate across repeated
                                      identical commands.

  Search routing accuracy             Percentage of search requests sent
                                      to the intended search destination.

  Approval correctness                Percentage of approval-controlled
                                      actions that follow the required
                                      approval path.

  UI responsiveness                   UI remains interactive during
                                      model, browser, and audio
                                      operations.

  Test stability                      Automated test results across
                                      repeated runs.
  -----------------------------------------------------------------------

## 16. Open decisions

The following product decisions need explicit confirmation before
implementation:

-   Whether compound commands should execute sequentially by default or
    require confirmation.
-   Which desktop applications should receive first-class tool
    integrations.
-   Whether screen observation should be session-based, action-based, or
    both.
-   Which actions require approval by default.
-   Which memory categories should persist across sessions.
-   Whether external model providers should be included in the 1.0
    release.

------------------------------------------------------------------------

**Document owner:** NIRA project\
**Specification principle:** Implement only requirements that fit the
existing architecture and preserve verified execution, user approval,
and user control.
