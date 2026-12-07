import React, { useEffect, useId, useRef } from "react";
import { AlertTriangle } from "lucide-react";
import { closeDialogAnimated } from "../utils/topLayer";
import { Button } from "./UiPrimitives";

/**
 * Accessible native <dialog> confirmation modal with safe initial focus and top-layer transitions.
 */
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = false,
  busy = false,
  onConfirm,
  onCancel,
}) {
  const dialogRef = useRef(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open) {
      if (!dlg.open) {
        dlg.removeAttribute("data-closing");
        dlg.showModal();
      }
    } else if (dlg.open) {
      closeDialogAnimated(dlg);
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      closedby="closerequest"
      aria-labelledby={titleId}
      aria-describedby={descId}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy && onCancel) onCancel();
      }}
      onClose={() => {
        if (dialogRef.current) {
          dialogRef.current.returnValue = "";
        }
      }}
      className="mm-dialog m-auto w-[min(92dvw,440px)] rounded-[12px] border border-[#E9E7E0] bg-[#FFFFFF] p-0 text-[#292927] shadow-[0_16px_40px_rgb(41_41_39_/_0.12)]"
    >
      {open && (
        <div className="p-5 space-y-4">
          <div className="flex items-start gap-3">
            {destructive && (
              <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] border border-[#EAC4C1] bg-[#FCEEEE] text-[#9F3D36]">
                <AlertTriangle className="h-4 w-4" aria-hidden="true" />
              </div>
            )}
            <div className="space-y-1.5 min-w-0">
              <h1 id={titleId} className="text-[15px] font-semibold text-[#292927]">
                {title}
              </h1>
              <p id={descId} className="text-xs text-[#77766F] leading-relaxed">
                {message}
              </p>
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 pt-3 border-t border-[#EFECE6]">
            <Button
              variant="secondary"
              size="sm"
              autoFocus
              disabled={busy}
              onClick={onCancel}
            >
              {cancelLabel}
            </Button>
            <Button
              variant={destructive ? "dangerSolid" : "primary"}
              size="sm"
              disabled={busy}
              onClick={onConfirm}
            >
              {busy ? "Working..." : confirmLabel}
            </Button>
          </div>
        </div>
      )}
    </dialog>
  );
}
