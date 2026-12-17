import 'nuclo';

type NodeSpec = ReturnType<typeof div>;

export type UploadFieldOptions = {
  required?: boolean;
  hint?: string;
  buttonLabel?: string;
  emptyLabel?: string;
};

export type UploadSlot = HTMLElement & {
  getUploadFile?: () => File | null;
  clearUploadFile?: () => void;
};

export function upload(name: string, title: string, accept: string, options: UploadFieldOptions = {}): NodeSpec {
  const {
    required = true,
    hint,
    buttonLabel = 'Escolher arquivo',
    emptyLabel = 'Nenhum arquivo escolhido',
  } = options;

  let fileLabel = emptyLabel;
  let dragActive = false;
  let selectedFile: File | null = null;

  const applyFile = (file: File | null) => {
    selectedFile = file;
    fileLabel = file?.name ?? emptyLabel;
    update();
  };

  const openFileSelector = (event: Event) => {
    event.preventDefault();
    const picker = document.createElement('input');
    picker.type = 'file';
    picker.accept = accept;
    picker.multiple = false;
    picker.addEventListener('change', () => {
      const file = picker.files?.[0] ?? null;
      if (file) applyFile(file);
      picker.remove();
    }, { once: true });
    picker.click();
  };

  return label(title, div({
    className: 'workspace-upload',
    'data-upload-field': name,
    'data-upload-required': required ? 'true' : 'false',
    'data-upload-label': title,
  }, on('mount', (element: HTMLDivElement) => {
    Object.defineProperty(element, 'getUploadFile', {
      value: () => selectedFile,
      configurable: true,
    });
    Object.defineProperty(element, 'clearUploadFile', {
      value: () => applyFile(null),
      configurable: true,
    });
  }),
    div({
      className: () => `workspace-upload-panel${dragActive ? ' is-dragover' : ''}`,
      onDragenter: (event: DragEvent) => {
        event.preventDefault();
        dragActive = true;
        update();
      },
      onDragover: (event: DragEvent) => event.preventDefault(),
      onDragleave: (event: DragEvent) => {
        if (event.currentTarget === event.target) {
          dragActive = false;
          update();
        }
      },
      onDrop: (event: DragEvent) => {
        event.preventDefault();
        dragActive = false;
        const file = event.dataTransfer?.files?.[0] ?? null;
        if (file) applyFile(file);
        else update();
      },
    },
      button({
        type: 'button',
        className: 'primary-button workspace-upload-button',
        'aria-label': buttonLabel,
        onClick: openFileSelector,
      }, buttonLabel),
      span({ className: 'workspace-upload-name', 'aria-live': 'polite' }, () => fileLabel),
      when(!!hint, span({ className: 'workspace-upload-hint' }, hint ?? '')),
    ),
  ));
}

export function appendUploadFiles(formElement: HTMLFormElement, data: FormData) {
  for (const slot of formElement.querySelectorAll<UploadSlot>('.workspace-upload[data-upload-field]')) {
    const fieldName = slot.dataset.uploadField;
    if (!fieldName) continue;
    const file = slot.getUploadFile?.() ?? null;
    if (file) data.append(fieldName, file);
  }
}

export function missingRequiredUpload(formElement: HTMLFormElement): string | null {
  for (const slot of formElement.querySelectorAll<UploadSlot>('.workspace-upload[data-upload-field]')) {
    if (slot.dataset.uploadRequired !== 'true') continue;
    if (!slot.getUploadFile?.()) {
      const label = slot.dataset.uploadLabel ?? slot.dataset.uploadField ?? 'arquivo';
      return `Selecione: ${label}.`;
    }
  }
  return null;
}

export function clearUploadFields(formElement: HTMLFormElement) {
  for (const slot of formElement.querySelectorAll<UploadSlot>('.workspace-upload[data-upload-field]')) {
    slot.clearUploadFile?.();
  }
}
