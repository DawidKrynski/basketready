Class BasketReady.Install.System Extends %RegisteredObject
{
ClassMethod Run() As %Status
{
    do ..TrustBundle()
    new $namespace
    set $namespace="%SYS"
    for user="SuperUser","_SYSTEM" {
        kill p
        set p("ChangePassword")=0
        set sc=##class(Security.Users).Modify(user,.p)
        if $system.Status.IsError(sc) { quit }
    }
    if $system.Status.IsError(sc) { quit sc }
    kill p
    set p("NameSpace")="SC",p("DispatchClass")="BasketReady.API.REST",p("AutheEnabled")=32,p("Enabled")=1,p("Recurse")=1
    if ##class(Security.Applications).Exists("/api/basketready") {
        set sc=##class(Security.Applications).Modify("/api/basketready",.p)
    } else {
        set sc=##class(Security.Applications).Create("/api/basketready",.p)
    }
    if $system.Status.IsError(sc) { quit sc }
    kill p
    set p("NameSpace")="SC",p("Path")="/usr/irissys/csp/sc",p("AutheEnabled")=32,p("Enabled")=1,p("CSPZENEnabled")=1,p("DeepSeeEnabled")=1
    if ##class(Security.Applications).Exists("/csp/basketready") {
        set sc=##class(Security.Applications).Modify("/csp/basketready",.p)
    } else {
        set sc=##class(Security.Applications).Create("/csp/basketready",.p)
    }
    if $system.Status.IsError(sc) { quit sc }
    kill p
    set p("Enabled")=1,p("Type")=0,p("VerifyPeer")=2,p("CAFile")="/tmp/basketready-ca.pem"
    if ##class(Security.SSLConfigs).Exists("BasketReadyHTTPS") {
        set sc=##class(Security.SSLConfigs).Modify("BasketReadyHTTPS",.p)
    } else {
        set sc=##class(Security.SSLConfigs).Create("BasketReadyHTTPS",.p)
    }
    quit sc
}
ClassMethod TrustBundle() [ Language = python ]
{
    import ssl
    import tempfile
    import time
    from pathlib import Path
    # A dedicated bundle avoids IRIS alerts for expired roots in the OS bundle.
    # Keep verification enabled and retain only roots valid for at least 31 days.
    context = ssl.create_default_context()
    trusted = []
    with tempfile.NamedTemporaryFile(mode="w+", suffix=".pem") as cert_file:
        for der in context.get_ca_certs(binary_form=True):
            pem = ssl.DER_cert_to_PEM_cert(der)
            cert_file.seek(0)
            cert_file.write(pem)
            cert_file.truncate()
            cert_file.flush()
            certificate = ssl._ssl._test_decode_cert(cert_file.name)
            if ssl.cert_time_to_seconds(certificate["notAfter"]) > time.time() + 31 * 86400:
                trusted.append(pem)
    if not trusted:
        raise RuntimeError("No valid trusted CA certificates")
    Path("/tmp/basketready-ca.pem").write_text("".join(trusted))
}
ClassMethod Tasks() As %Status
{
    new $namespace
    set $namespace="%SYS"
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM %SYS.Task WHERE Name='BasketReady Refresh'")
    if rs.%Next() { set t=##class(%SYS.Task).%OpenId(rs.%Get("ID")) } else { set t=##class(%SYS.Task).%New() }
    set t.Name="BasketReady Refresh",t.NameSpace="SC",t.TaskClass="BasketReady.Task.Refresh",t.RunAsUser="_SYSTEM"
    set t.DailyFrequency=1,t.DailyFrequencyTime=0,t.DailyIncrement=1,t.TimePeriod=0,t.StartDate=+$h
    quit t.%Save()
}
}
