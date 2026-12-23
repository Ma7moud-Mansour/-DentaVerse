import { useCallback, useEffect, useRef, useState } from "react";

export function useWorkbench() {
  const [state, setState] = useState(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const [pendingAction, setPendingAction] = useState("");
  const socket = useRef(null);
  const current = useRef(null);
  useEffect(() => {
    let stopped = false,
      retry;
    function connect() {
      const ws = new WebSocket(
        `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`,
      );
      socket.current = ws;
      ws.onmessage = ({ data }) => {
        if (stopped) return;
        try {
          const message = JSON.parse(data);
          if (message.type === "state") {
            current.current = message.state;
            setState(message.state);
            setConnected(true); // Authoritative snapshot, not just an open transport.
            setPendingAction("");
          } else if (message.type === "pose") {
            setState((previous) => {
              if (!previous || message.session_id !== previous.session.id)
                return previous;
              return {
                ...previous,
                session: message.session ?? previous.session,
                ...Object.fromEntries(
                  [
                    "screen_gaze",
                    "object",
                    "object_control",
                  ]
                    .filter((k) => k in message)
                    .map((k) => [k, message[k]]),
                ),
                hand_control: message.hand_control ?? previous.hand_control,
                warning:
                  message.warning !== undefined
                    ? message.warning
                    : previous.warning,
                gaze:
                  message.gaze !== undefined ? message.gaze : previous.gaze,
                gaze_heatmap:
                  message.gaze_heatmap !== undefined
                    ? message.gaze_heatmap
                    : previous.gaze_heatmap,
                vision: { ...previous.vision, pose: message.pose },
              };
            });
          } else if (message.type === "error") {
            setPendingAction("");
            setError(message.error);
          }
        } catch {
          setError(
            "Received an unreadable server message. Reconnect the workspace.",
          );
        }
      };
      ws.onclose = () => {
        if (stopped) return;
        setConnected(false);
        retry = setTimeout(connect, 1500);
      };
      ws.onerror = () => ws.close();
    }
    connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      socket.current?.close();
    };
  }, []);
  const send = useCallback((type, payload = {}, silent = false) => {
    if (socket.current?.readyState !== WebSocket.OPEN || !current.current) {
      setError("Reconnect the coordinator before changing the workspace.");
      return false;
    }
    // Continuous per-frame sends (drag-rotate, drag-move, wheel zoom) pass
    // silent=true -- without it, every pointer-move during a drag flashed the
    // "Updating your workspace..." banner on and off, forcing a re-render of
    // the whole app shell dozens of times a second and making the drag itself
    // feel laggy.
    if (!silent) setPendingAction(type);
    socket.current.send(
      JSON.stringify({
        version: 1,
        source: "ui",
        type,
        payload,
        session_id: current.current.session.id,
        event_id: crypto.randomUUID(),
        timestamp: Date.now() / 1000,
      }),
    );
    return true;
  }, []);
  return {
    state,
    connected,
    send,
    error,
    pendingAction,
    clearError: () => setError(""),
  };
}
