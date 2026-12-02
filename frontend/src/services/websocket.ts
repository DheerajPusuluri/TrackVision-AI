import type { TrackingEvent } from "../types/events";
import { WS_URL } from "./config";

export function connectWebSocket(
  onMessage: (event: TrackingEvent) => void,
  onError?: (error: Event) => void
): WebSocket {
  const socket = new WebSocket(WS_URL);

  socket.onmessage = (message) => {
    try {
      const event = JSON.parse(message.data) as TrackingEvent;
      onMessage(event);
    } catch (error) {
      console.error("Invalid WebSocket event:", error);
    }
  };

  socket.onerror = (error) => {
    console.error("WebSocket connection error:", error);
    onError?.(error);
  };

  return socket;
}