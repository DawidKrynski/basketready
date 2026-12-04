export function createPlanRefresh(refresh: (announce: boolean) => Promise<void>) {
  let pending: Promise<void> | undefined;
  function load(announce = false, afterWrite = false): Promise<void> {
    if (pending) {
      // A read already in flight may have captured stock before the write.
      // Wait for it, then fetch again even when that earlier read failed.
      if (afterWrite) return pending.catch(() => {}).then(() => load(announce));
      return pending;
    }
    pending = refresh(announce).finally(() => {
      pending = undefined;
    });
    return pending;
  }
  return load;
}
