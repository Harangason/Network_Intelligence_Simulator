// A draft is editable input, never a confirmed wizard request or write authority.
export function projectIntakeKey(projectId: string) {
  return `networkis:project-intake:v1:${projectId}`;
}

export function parseProjectIntake(raw: string | null, projectId: string): string | null {
  try {
    const value = JSON.parse(raw ?? 'null');
    return value?.projectId === projectId && typeof value.requirement === 'string'
      && value.requirement.trim().length > 0 && value.requirement.length <= 16000
      ? value.requirement : null;
  } catch { return null; }
}

// Larger editable drafts are stored independently of sessionStorage and of
// the server-owned, started wizard. IndexedDB survives closing the tab.
let draftDatabase: Promise<IDBDatabase> | undefined;

function openDraftDatabase() {
  return draftDatabase ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('networkis-wizard', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('intake');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export async function readIntakeDraft<T>(projectId: string, mode: string): Promise<T | null> {
  const db = await openDraftDatabase();
  return new Promise((resolve, reject) => {
    const request = db.transaction('intake').objectStore('intake').get([projectId, mode]);
    request.onsuccess = () => {
      const entry = request.result;
      resolve(entry?.schema === 1 && entry.projectId === projectId && entry.mode === mode ? entry.state ?? null : null);
    };
    request.onerror = () => reject(request.error);
  });
}

export async function saveIntakeDraft<T>(projectId: string, mode: string, state: T): Promise<void> {
  const db = await openDraftDatabase();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction('intake', 'readwrite');
    transaction.objectStore('intake').put({ schema: 1, projectId, mode, state }, [projectId, mode]);
    transaction.oncomplete = () => resolve();
    transaction.onabort = transaction.onerror = () => reject(transaction.error);
  });
}
