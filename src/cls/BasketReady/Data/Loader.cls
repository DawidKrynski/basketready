Class BasketReady.Data.Loader Extends %RegisteredObject
{

ClassMethod LoadDir(dir As %String) As %Status [ Language = python ]
{
    import sys
    from pathlib import Path
    import iris

    python_dir = str(Path(dir).resolve().parents[1] / "src" / "python")
    if python_dir not in sys.path:
        sys.path.insert(0, python_dir)
    try:
        from basketready.loader import load_dir
        load_dir(dir, iris)
    except Exception as exc:
        print(f"BasketReady load failed: {exc}", flush=True)
        return iris.cls("%SYSTEM.Status").Error(5001, str(exc))
    return 1
}

}
