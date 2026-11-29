#!/usr/bin/env python3
"""Source-checked Android staged Swift fixes from compiler evidence (25).

Preserve all original Apple TV source and Signal functionality. Break a
complex diagnostic SwiftUI body into smaller typed subviews, and expose the
backdrop state-owner class after Skip's SwiftUI visibility promotions.
"""
import argparse,json
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument("--source-root",required=True,type=Path)
p.add_argument("--report",required=True,type=Path)
a=p.parse_args()
root=a.source_root.resolve()
backdrop=root/"SignalDashboardBackdrop.swift"
diagnostic=root/"DiagnosticsDeveloperToolsManager.swift"
for f in (backdrop,diagnostic):
    if not f.is_file():p.error("Missing original F143 source: "+str(f))
b=backdrop.read_text(encoding="utf-8")
old="@MainActor private final class SignalBackdropBitmapOwner: ObservableObject {"
if b.count(old)!=1:p.error("Backdrop owner signature changed")
if "SignalBackdropBitmapOwner()" not in b:p.error("Backdrop owner no longer used")
b=b.replace(old,"@MainActor final class SignalBackdropBitmapOwner: ObservableObject {",1)
d=diagnostic.read_text(encoding="utf-8")
marker="struct DiagnosticsDeveloperToolsPanel: View {"
if d.count(marker)!=1:p.error("Diagnostics panel signature changed")
index=d.index(marker)
panel=d[index:]
expected=[
 'VStack(alignment: .leading, spacing: 14) {',
 'ForEach(manager.snapshots.prefix(8)) { snapshot in',
 'ForEach(snapshot.details.prefix(5), id: \\.self) { line in',
 'if let note = manager.lastDeveloperNote, !note.isEmpty {',
 'if manager.snapshots.isEmpty {'
]
if any(panel.count(x)!=1 for x in expected):
    p.error("Diagnostics panel body changed: refusing unchecked replacement")
if panel.count("var body: some View {")!=1 or not panel.rstrip().endswith("}"):
    p.error("Diagnostics panel no longer the sole trailing view")
view=r"""struct DiagnosticsDeveloperToolsPanel: View {
    @ObservedObject var manager: DiagnosticsDeveloperToolsManager

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            heading
            developerNote
            snapshotRows
            emptyMessage
        }
        .padding(20)
        .background(RoundedRectangle(cornerRadius: 24, style: .continuous).fill(Color.black.opacity(0.42)))
        .overlay(RoundedRectangle(cornerRadius: 24, style: .continuous).stroke(Color.white.opacity(0.10), lineWidth: 1))
    }

    private var heading: some View {
        HStack(spacing: 12) {
            Image(systemName: "stethoscope")
                .font(.system(size: 30, weight: .black))
                .foregroundStyle(.cyan)
            VStack(alignment: .leading, spacing: 3) {
                Text("Diagnostics")
                    .font(.system(size: 30, weight: .black, design: .rounded))
                    .foregroundStyle(.white)
                Text("Read-only developer snapshots for production QA.")
                    .font(.system(size: 15, weight: .semibold, design: .rounded))
                    .foregroundStyle(.white.opacity(0.62))
            }
        }
    }

    @ViewBuilder private var developerNote: some View {
        if let note = manager.lastDeveloperNote, !note.isEmpty {
            Text(note)
                .font(.system(size: 14, weight: .bold, design: .rounded))
                .foregroundStyle(.orange.opacity(0.9))
        }
    }

    private var snapshotRows: some View {
        ForEach(manager.snapshots.prefix(8)) { snapshot in
            snapshotRow(snapshot)
        }
    }

    private func snapshotRow(_ snapshot: DiagnosticsDeveloperToolsManager.Snapshot) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("\(snapshot.area.rawValue) • \(snapshot.title)")
                .font(.system(size: 17, weight: .black, design: .rounded))
                .foregroundStyle(.white)
            Text(snapshot.status)
                .font(.system(size: 14, weight: .bold, design: .rounded))
                .foregroundStyle(.cyan.opacity(0.9))
            ForEach(snapshot.details.prefix(5), id: \.self) { line in
                Text(line)
                    .font(.system(size: 13, weight: .semibold, design: .rounded))
                    .foregroundStyle(.white.opacity(0.62))
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 16, style: .continuous).fill(Color.white.opacity(0.055)))
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(Color.white.opacity(0.08), lineWidth: 1))
    }

    @ViewBuilder private var emptyMessage: some View {
        if manager.snapshots.isEmpty {
            Text("No diagnostics captured yet.")
                .font(.system(size: 15, weight: .semibold, design: .rounded))
                .foregroundStyle(.white.opacity(0.58))
        }
    }
}
"""
if "struct " in panel[len(marker):]:
    p.error("Additional types after diagnostics panel; refusing to truncate")
d=d[:index]+view
backdrop.write_text(b,encoding="utf-8")
diagnostic.write_text(d,encoding="utf-8")

# The preview namespace is unused by the actual tab renderer. SkipFuseUI
# explicitly marks Namespace.init unavailable; retain the identical static
# preview by using the renderer's existing optional nil namespace.
menu=root/"SignalTopMenuVisuals.swift"
m=menu.read_text(encoding="utf-8")
if m.count("    @Namespace private var previewSelection\n")!=1 or m.count("selectionNamespace: previewSelection")!=1 or m.count("previewSelection")!=2 or m.count("selectionNamespace")!=2 or "var selectionNamespace: Namespace.ID? = nil" not in m:
    p.error("Top menu preview namespace usage changed; refusing unchecked repair")
m=m.replace("    @Namespace private var previewSelection\n","",1).replace("selectionNamespace: previewSelection","selectionNamespace: nil",1)
menu.write_text(m,encoding="utf-8")

# Native Fuse uses Swift Observation rather than Combine object wrappers.
# Migrate the three affected owners and their view storage together.
import re

def observable_owner(source, name):
    signature = r'\bfinal class ' + name + r': ObservableObject \{'
    source, count = re.subn(signature, 'final class ' + name + ' {', source)
    if count != 1:
        p.error("Unexpected observation owner signature: " + name)
    source, count = re.subn(r'(?m)^([ \t]*(?:@MainActor[ \t]+)?)(final class '+name+r'\b)', r'\1@Observable \2', source)
    if count != 1:
        p.error("Cannot annotate observation owner: " + name)
    # Owner declarations end at the next unindented closing brace.
    start = source.index('final class '+name+' {')
    end = source.find('\n}', start)
    if end < 0:
        p.error("Cannot locate owner boundary: " + name)
    body = source[start:end]
    body, count = re.subn(r'@Published[ \t]+', '', body)
    if not count:
        p.error("No published state found: " + name)
    if 'objectWillChange' in body:
        p.error("Explicit Combine notifications require separate migration: " + name)
    return source[:start]+body+source[end:]

def observation_import(source):
    if 'import Observation\n' not in source:
        source = 'import Observation\n' + source
    return source

phone = root/"SignalPhoneSetupServer.swift"
phone_view = root/"SignalPhoneSetupSection.swift"
art = root/"RemoteImageFit.swift"
phone_text = observation_import(observable_owner(phone.read_text(), "SignalPhoneSetupServer"))
art_text = art.read_text()
boundary = art_text.index("#else\n\nimport Foundation")
art_text = art_text[:boundary] + observation_import(observable_owner(art_text[boundary:], "PremiumRemoteImageLoader")).replace("import Observation\n#else", "#else\nimport Observation", 1)
b = observation_import(observable_owner(b, "SignalBackdropBitmapOwner"))
pv = phone_view.read_text()

def state_owner(source, prop):
    source, count = re.subn(r'(@StateObject)([ \t]+(?:private[ \t]+)?var[ \t]+'+prop+r'\b)', r'@State\2', source)
    if count != 1:
        p.error("Unexpected view state declaration: " + prop)
    return source

pv = state_owner(pv, "server")
b = state_owner(state_owner(b, "loader"), "bitmap")
for file, source in [(phone,phone_text),(phone_view,pv),(art,art_text),(backdrop,b)]:
    file.write_text(source, encoding="utf-8")

# Follow-up compiler evidence: migrate the remaining consumers of the
# already-migrated image loader and replace its publisher subscription.
app = root/"DebridChannelsTVOSApp.swift"
app_text=app.read_text(encoding="utf-8")
app_text, count = re.subn(r'@StateObject(?=[ \t]+(?:private[ \t]+)?var[ \t]+\w+[ \t]*=[ \t]*PremiumRemoteImageLoader\()', '@State', app_text)
if count < 2:
    p.error("Expected remaining artwork loader consumers")
app.write_text(app_text, encoding="utf-8")
b=backdrop.read_text(encoding="utf-8")
old=".onReceive(loader.$image) { image in"
if b.count(old)!=1:
    p.error("Backdrop publisher anchor changed")
# Observe the image itself, including its initial value, rather than a
# Combine publisher. The existing target check and render body stay intact.
b=b.replace(old, ".onChange(of: loader.image, initial: true) { _, image in", 1)
# Non-observable cleanup handles must remain accessible from deinit.
def cleanup_handle(source, name, allowed_types=None):
    # Dry-run sees original declarations; full build may have promoted
    # visibility or substituted the LAN transport. Preserve the declaration.
    pattern=r'(?m)^([ \t]*)((?:private[ \t]+|internal[ \t]+)?var[ \t]+'+name+r'\b[ \t]*[:=][^\n]+)'
    matches=list(re.finditer(pattern,source))
    if len(matches)!=1:
        candidates=[line.strip() for line in source.splitlines() if re.search(r'\bvar\s+'+name+r'\b',line)]
        p.error("Cleanup handle signature changed: "+name+"; declarations="+repr(candidates))
    m=matches[0]
    if allowed_types and not any(t in m.group(2) for t in allowed_types):
        p.error("Unexpected cleanup handle type: "+m.group(2))
    return source[:m.start()]+m.group(1)+'@ObservationIgnored nonisolated(unsafe) '+m.group(2)+source[m.end():]
# Restrict the cleanup migration to the observable bitmap owner.
# Another class in this file also owns a BlockOperation.
owner_start=b.index("final class SignalBackdropBitmapOwner {")
owner_end=b.index("\n}",owner_start)
owner_body=b[owner_start:owner_end]
owner_body=cleanup_handle(owner_body,"operation",("BlockOperation",))
b=b[:owner_start]+owner_body+b[owner_end:]
backdrop.write_text(b,encoding="utf-8")
phone_text=phone.read_text(encoding="utf-8")
phone_text=cleanup_handle(phone_text,"listener",("NWListener","SignalLANListener"))
phone_text=cleanup_handle(phone_text,"clock",("DispatchSourceTimer",))
phone_text=cleanup_handle(phone_text,"peers")
phone.write_text(phone_text,encoding="utf-8")

# Migrate lifecycle and frame owners without changing their arbitration.
# The frame revision has exactly one publisher consumer, the animation
# coordinator. Preserve that notification using a weak-capturing callback.
for filename, name in [("UnitySurfaceLifecycleCoordinator.swift","UnitySurfaceLifecycleCoordinator"),("UnityFrameRuntime.swift","UnityFrameRuntime")]:
    file=root/filename
    source=file.read_text(encoding="utf-8")
    source=observation_import(observable_owner(source,name))
    if name=="UnityFrameRuntime":
        old="    private let revisionWaiters = UnityFrameRevisionWaiterHub()"
        assert source.count(old)==1, "Frame waiter anchor changed"
        source=source.replace(old, "    @ObservationIgnored var revisionDidChange: (() -> Void)?\n"+old,1)
        old="        revisionWaiters.publish(revision)"
        assert source.count(old)==1, "Frame revision anchor changed"
        source=source.replace(old,old+"\n        revisionDidChange?()",1)
    file.write_text(source,encoding="utf-8")
animation=root/"UnityAnimationCoordinator.swift"
source=animation.read_text(encoding="utf-8")
old="""        frameRuntimeSubscription = frameRuntime.$revision
            .dropFirst()
            .sink { [weak self] _ in
                guard let self else { return }
                self.revision &+= 1
            }"""
new="""        frameRuntime.revisionDidChange = { [weak self] in
            guard let self else { return }
            self.revision &+= 1
        }"""
assert source.count(old)==1, "Frame revision consumer changed"
source=source.replace(old,new,1)
old="    private var frameRuntimeSubscription: AnyCancellable?\n"
assert source.count(old)==1, "Frame subscription storage changed"
animation.write_text(source.replace(old,"",1),encoding="utf-8")

# Preserve the process-wide Unity navigation authority using native Observation.
core=root/"UnityAppCore.swift"
source=core.read_text(encoding="utf-8")
source=source.replace("import Combine\n","import SkipFuseUI\n",1)
source=observation_import(source)
source=source.replace("final class UnityAppCore: ObservableObject {","@Observable final class UnityAppCore {",1)
source=source.replace("@Published private(set) var ","private(set) var ")
source=source.replace("private var systemCancellables: Set<AnyCancellable> = []","@ObservationIgnored private var systemObservers: [NSObjectProtocol] = []")
source=source.replace("import UIKit\n","import Foundation\n#if canImport(UIKit)\nimport UIKit\n#endif\n",1)
source,count=re.subn(r'NotificationCenter.default.publisher\(for: ([^\n]+)\)\n\s*\.receive\(on: DispatchQueue.main\)\n\s*\.sink \{ \[weak self\] _ in(.*?)\n\s*\}\n\s*\.store\(in: &systemCancellables\)',r'systemObservers.append(NotificationCenter.default.addObserver(forName: \1, object: nil, queue: .main) { [weak self] _ in\2\n            })',source,flags=re.S)
assert count==3, "Unity notification subscriptions changed"
source=source.replace("UIApplication.didReceiveMemoryWarningNotification",'Notification.Name("UIApplicationDidReceiveMemoryWarningNotification")')
core.write_text(source,encoding="utf-8")
for file in root.glob("*.swift"):
    source=file.read_text(encoding="utf-8")
    updated=re.sub(r'@EnvironmentObject\s+(?:private\s+)?var unityCore: UnityAppCore', '@Environment(UnityAppCore.self) var unityCore',source)
    updated=re.sub(r'@(StateObject|ObservedObject)\s+(?:private\s+)?var unityCore = UnityAppCore.shared','@State var unityCore = UnityAppCore.shared',updated)
    updated=updated.replace(".environmentObject(unityCore)",".environment(unityCore)")
    if updated!=source:
        file.write_text(updated,encoding="utf-8")
app=root/"DebridChannelsTVOSApp.swift"
source=app.read_text(encoding="utf-8")
source=source.replace("fileprivate struct LiveTVGuideScheduleCell: View {","struct LiveTVGuideScheduleCell: View {")
app.write_text(source,encoding="utf-8")

# FoundationNetworking is a separate module on Android. Import it in
# every staged source that uses its API, including conditionally compiled
# consumers. No URLSession configuration or TLS policy is changed.
network_symbols = re.compile(r'\b(?:URLSession(?:Configuration|Task|DataTask|DownloadTask|Delegate|TaskDelegate|DataDelegate|DownloadDelegate|WebSocketTask)?|URLRequest|HTTPURLResponse|URLResponse|HTTPCookie(?:Storage)?|URLCredential(?:Storage)?|URLAuthenticationChallenge|URLProtectionSpace|URLCache|CachedURLResponse)\b')
network_files = []
for file in root.glob("*.swift"):
    # The audited HTTP adapter is installed later using a byte-exact hash gate.
    # Do not alter its input; the replacement supplies its own imports.
    if file.name == "PlainHTTPClient.swift":
        continue
    source = file.read_text(encoding="utf-8")
    if network_symbols.search(source):
        # An existing import may be inside an Apple-only conditional.
        prefix = "#if canImport(FoundationNetworking)\nimport FoundationNetworking\n#endif\n"
        if not source.startswith(prefix):
            file.write_text(prefix + source, encoding="utf-8")
        network_files.append(file.name)
assert "SignalSportsWebSource.swift" in network_files
assert "SignalYouTubeTrailerResolver.swift" in network_files
print("FoundationNetworking coverage:", ", ".join(sorted(network_files)))

# CatalogStore has no live Combine subscriptions or explicit publisher sends.
# Preserve its single instance and all didSet hooks, including Unity tab arbitration.
catalog=root/"CatalogStore.swift"
source=catalog.read_text(encoding="utf-8")
start=source.index("final class CatalogStore: ObservableObject {")
end=source.index("\n}",start)
body=source[start:end]
assert not re.search(r'(?m)^[ \t]*(?!//)[^\n]*\bobjectWillChange\.send\(',body)
body=body.replace("final class CatalogStore: ObservableObject {","@Observable final class CatalogStore {",1)
body,n=re.subn(r'(?m)^([ \t]*)@Published[ \t]+',r'\1',body)
assert n>=60, "Catalog published state inventory changed"
source=source[:start]+body+source[end:]
catalog.write_text(observation_import(source),encoding="utf-8")
animation=root/"UnityAnimationCoordinator.swift"
source=animation.read_text(encoding="utf-8")
source=observation_import(observable_owner(source,"UnityAnimationCoordinator"))
animation.write_text(source.replace("import Combine\n","",1),encoding="utf-8")
count=0
for file in root.glob("*.swift"):
    source=file.read_text(encoding="utf-8")
    updated,n=re.subn(r'@EnvironmentObject[ \t]+(?:private[ \t]+)?var store:[ \t]*CatalogStore\b','@Environment(CatalogStore.self) var store',source)
    count+=n
    updated=re.sub(r'@StateObject[ \t]+(?:private[ \t]+)?var store[ \t]*=[ \t]*CatalogStore\(\)','@State var store = CatalogStore()',updated)
    updated=updated.replace(".environmentObject(store)",".environment(store)")
    updated=re.sub(r'@ObservedObject[ \t]+(?:private[ \t]+)?var unityAnimations[ \t]*=[ \t]*UnityAnimationCoordinator.shared','@State var unityAnimations = UnityAnimationCoordinator.shared',updated)
    if source!=updated:
        file.write_text(updated,encoding="utf-8")
assert count>=35, "Catalog environment consumer inventory changed"
print("Migrated CatalogStore environment consumers:",count)

a.report.parent.mkdir(parents=True,exist_ok=True)
a.report.write_text(json.dumps({
 "backdrop_owner_visibility":"internal",
 "native_observation_migration":["SignalPhoneSetupServer","PremiumRemoteImageLoader","SignalBackdropBitmapOwner"],
 "diagnostics_view":"split into heading/note/rows/empty components",
 "top_menu_preview_namespace":"removed unused unavailable wrapper; same static renderer",
 "original_zip_modified":False,
 "full_android_compile_verified":False
},indent=2)+"\n",encoding="utf-8")
print("Patched two confirmed compiler blockers in staged Signal Swift sources")
