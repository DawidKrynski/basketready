export class DecisionGate {
  private revision = 0;
  private version: string | undefined;

  beginRefresh(): number {
    this.invalidate();
    return this.revision;
  }

  acceptPlan(revision: number, version: unknown): boolean {
    if (revision !== this.revision) return false;
    if (typeof version !== "string" || !version.trim()) return false;
    this.version = version;
    return true;
  }

  canDecide(version: string | undefined): boolean {
    return version !== undefined && version === this.version;
  }

  beginDecision(version: string | undefined): boolean {
    if (!this.canDecide(version)) return false;
    // A write can commit even if its response is lost. Only a new plan read
    // can restore permission to make another choice.
    this.invalidate();
    return true;
  }

  invalidate(): void {
    this.revision += 1;
    this.version = undefined;
  }
}
