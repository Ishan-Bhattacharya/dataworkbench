import type { ReactElement } from "react";

import { Dialog } from "./Dialog";

export function ConfirmDelete({
  name,
  detail,
  remove,
  close,
}: {
  name: string;
  detail: string;
  remove: () => void;
  close: () => void;
}): ReactElement {
  function accept(): void {
    close();
    remove();
  }
  return (
    <Dialog role="alertdialog" title={`Delete ${name}?`} detail={detail} close={close}>
      <div className="flex justify-end gap-2">
        <button type="button" className="button" onClick={close}>
          Cancel
        </button>
        <button type="button" className="button text-danger" onClick={accept}>
          Delete
        </button>
      </div>
    </Dialog>
  );
}
