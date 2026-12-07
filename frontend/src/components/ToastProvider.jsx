import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { supportsNativePopover } from "../utils/topLayer";

const ToastContext = createContext(null);

const TONE_META = {
  success: {
    icon: CheckCircle2,
    cls: "border-[#C5DFD1] bg-white text-[#292927]",
    iconCls: "text-[#2E6F56]",
  },
  error: {
    icon: AlertTriangle,
    cls: "border-[#EAC4C1] bg-[#FCEEEE] text-[#8C332C]",
    iconCls: "text-[#9F3D36]",
  },
  info: {
    icon: Info,
    cls: "border-[#E9E7E0] bg-white text-[#292927]",
    iconCls: "text-[#477B70]",
  },
};

/**
 * Stackable top-layer toast notifications using native popover="manual" with focus/hover pause,
 * polite ARIA announcements, and automatic suppression while a modal <dialog> is open.
 */
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const [announcement, setAnnouncement] = useState("");
  const popoverRef = useRef(null);
  const timersRef = useRef(new Map());
  const deferredRef = useRef([]);
  const pausedRef = useRef(false);
  const lastTriggerRef = useRef(null);

  const dismiss = useCallback((id) => {
    const t = timersRef.current.get(id);
    if (t) {
      clearTimeout(t);
      timersRef.current.delete(id);
    }
    setToasts((prev) => {
      const next = prev.filter((item) => item.id !== id);
      if (next.length === 0 && lastTriggerRef.current && document.contains(lastTriggerRef.current)) {
        const container = popoverRef.current;
        if (container && container.contains(document.activeElement)) {
          lastTriggerRef.current.focus();
        }
      }
      return next;
    });
  }, []);

  const scheduleDismiss = useCallback(
    (id, durationMs = 4500) => {
      if (durationMs <= 0) return;
      const existing = timersRef.current.get(id);
      if (existing) clearTimeout(existing);
      const timer = setTimeout(() => {
        if (!pausedRef.current) {
          dismiss(id);
        } else {
          scheduleDismiss(id, 1500);
        }
      }, durationMs);
      timersRef.current.set(id, timer);
    },
    [dismiss]
  );

  const showToastNow = useCallback(
    ({ title, description = "", tone = "info", durationMs = 3200 }) => {
      lastTriggerRef.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const item = { id, title, description, tone };
      setToasts((prev) => [...prev.slice(-1), item]);
      const msg = description ? `${title}. ${description}` : title;
      if (typeof document !== "undefined" && typeof document.ariaNotify === "function") {
        document.ariaNotify(msg, { priority: tone === "error" ? "high" : "normal" });
      } else {
        setAnnouncement("");
        requestAnimationFrame(() => setAnnouncement(msg));
      }
      scheduleDismiss(id, durationMs);
      return id;
    },
    [scheduleDismiss]
  );

  const notify = useCallback(
    (payload) => {
      // Suppress toast notification display while modal <dialog> makes outside page inert
      if (document.querySelector("dialog:modal")) {
        deferredRef.current.push(payload);
        return null;
      }
      return showToastNow(payload);
    },
    [showToastNow]
  );

  useEffect(() => {
    const handleDialogClose = () => {
      if (deferredRef.current.length === 0) return;
      if (document.querySelector("dialog:modal")) return;
      const queued = deferredRef.current.splice(0, deferredRef.current.length);
      queued.forEach((payload) => showToastNow(payload));
    };
    document.addEventListener("close", handleDialogClose, true);
    return () => document.removeEventListener("close", handleDialogClose, true);
  }, [showToastNow]);

  useEffect(() => {
    const el = popoverRef.current;
    if (!el || !supportsNativePopover()) return;
    if (toasts.length > 0 && !document.querySelector("dialog:modal")) {
      try {
        if (!el.matches(":popover-open")) {
          el.showPopover();
        }
      } catch {
        // Ignore if detached or unsupported
      }
    } else {
      try {
        if (el.matches(":popover-open")) {
          el.hidePopover();
        }
      } catch {
        // Ignore
      }
    }
  }, [toasts.length]);

  useEffect(() => {
    return () => {
      timersRef.current.forEach((t) => clearTimeout(t));
      timersRef.current.clear();
    };
  }, []);

  return (
    <ToastContext.Provider value={{ notify, dismiss }}>
      {children}

      {/* Centralized non-visual fallback live region (modern-web-guidance: accessibility & toast) */}
      <p className="visually-hidden">Notification announcements</p>
      <div aria-live="polite" aria-atomic="true" className="visually-hidden">
        {announcement}
      </div>

      <div
        ref={popoverRef}
        id="mm-toast-region"
        role="region"
        aria-label="Notifications"
        popover="manual"
        onMouseEnter={() => {
          pausedRef.current = true;
        }}
        onMouseLeave={() => {
          pausedRef.current = false;
        }}
        onFocusCapture={() => {
          pausedRef.current = true;
        }}
        onBlurCapture={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) {
            pausedRef.current = false;
          }
        }}
        className={`mm-toast-popover bg-transparent p-0 border-0 ${
          toasts.length === 0 ? "pointer-events-none" : ""
        }`}
      >
        {toasts.length > 0 && (
          <div className="flex flex-col gap-2">
            {toasts.map((toast) => {
              const meta = TONE_META[toast.tone] || TONE_META.info;
              const Icon = meta.icon;
              return (
                <div
                  key={toast.id}
                  className={`flex items-start gap-2.5 rounded-[10px] border px-3.5 py-2.5 shadow-[0_8px_24px_rgb(41_41_39_/_0.08)] ${meta.cls}`}
                >
                  <Icon className={`h-4 w-4 shrink-0 mt-0.5 ${meta.iconCls}`} aria-hidden="true" />
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-semibold leading-snug">{toast.title}</div>
                    {toast.description && (
                      <div className="mt-0.5 text-[11px] text-[#77766F] leading-relaxed break-words">
                        {toast.description}
                      </div>
                    )}
                  </div>
                  <button
                    type="button"
                    aria-label={`Close notification: ${toast.title}`}
                    onClick={() => dismiss(toast.id)}
                    className="min-h-[24px] min-w-[24px] inline-flex items-center justify-center rounded text-[#99978F] hover:bg-[#F3F2EE] hover:text-[#292927]"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    return {
      notify: () => null,
      dismiss: () => {},
    };
  }
  return ctx;
}
