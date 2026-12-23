import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:file_selector/file_selector.dart';
import 'package:webview_flutter_android/webview_flutter_android.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:webview_flutter_wkwebview/webview_flutter_wkwebview.dart';
import 'package:url_launcher/url_launcher.dart';

const configuredUrl = String.fromEnvironment('TIA_BACKEND_URL', defaultValue: 'https://ditect.hugotech.co.tz');
const releaseRepo = String.fromEnvironment('HLD_GITHUB_REPO');
void main() => runApp(const TruthApp());

bool newerVersion(String candidate, String current) {
  final format = RegExp(r'^\d+\.\d+\.\d+$');
  if (!format.hasMatch(candidate) || !format.hasMatch(current)) return false;
  final a = candidate.split('.').map(int.parse).toList();
  final b = current.split('.').map(int.parse).toList();
  for (var i = 0; i < 3; i++) {
    if (a[i] != b[i]) return a[i] > b[i];
  }
  return false;
}
class TruthApp extends StatelessWidget {
  const TruthApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false, title: 'Hugo Lie Detector',
    theme: ThemeData(useMaterial3: true, colorSchemeSeed: const Color(0xff779ce0), brightness: Brightness.dark),
    home: const Workspace(),
  );
}
class Workspace extends StatefulWidget {
  const Workspace({super.key});
  @override
  State<Workspace> createState() => _WorkspaceState();
}
class _WorkspaceState extends State<Workspace> with WidgetsBindingObserver {
  WebViewController? controller;
  Uri? home, updateUrl;
  String? updateVersion, error;
  String installed = '';
  int progress = 0;
  bool checking = false;
  Timer? timer;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    final uri = Uri.tryParse(configuredUrl);
    if (uri == null || uri.scheme != 'https' || uri.host.isEmpty || uri.userInfo.isNotEmpty || uri.hasQuery || uri.hasFragment) {
      error = 'Build configuration missing: set the HTTPS Railway URL.';
      return;
    }
    home = uri.resolve('/login');
    controller = WebViewController(onPermissionRequest: handlePermission)
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(const Color(0xff0b1222))
      ..setNavigationDelegate(NavigationDelegate(
        onProgress: (value) { if (mounted) setState(() => progress = value); },
        onPageStarted: (_) { if (mounted) setState(() => error = null); },
        onWebResourceError: (failure) { if (failure.isForMainFrame == true && mounted) setState(() => error = 'Server unavailable. Check your connection and try again.'); },
        onNavigationRequest: (request) {
          final target = Uri.tryParse(request.url);
          if (target == null || target.scheme != 'https' || target.origin != uri.origin) return NavigationDecision.prevent;
          return NavigationDecision.navigate;
        },
      ))
      ..loadRequest(home!);
    final platform = controller?.platform;
    if (platform is AndroidWebViewController) {
      platform.setOnShowFileSelector(selectDocuments);
    }
    checkUpdate();
    timer = Timer.periodic(const Duration(minutes: 15), (_) => checkUpdate());
  }
  Future<List<String>> selectDocuments(FileSelectorParams params) async {
    try {
      final current = Uri.tryParse(await controller?.currentUrl() ?? '');
      if (current == null || current.origin != home?.origin || params.mode == FileSelectorMode.save) return [];
      final List<XFile> files;
      if (params.mode == FileSelectorMode.openMultiple) {
        files = await openFiles();
      } else {
        final file = await openFile();
        files = file == null ? [] : [file];
      }
      final after = Uri.tryParse(await controller?.currentUrl() ?? '');
      if (!mounted || after == null || after.origin != home?.origin || files.length > 10) return [];
      final chosen = <String>[];
      for (final file in files) {
        if (await file.length() > 20 * 1024 * 1024) {
          if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Maximum file size is 20 MB.')));
          return [];
        }
        final path = file.path;
        final parsed = Uri.tryParse(path);
        chosen.add(parsed != null && (parsed.scheme == 'content' || parsed.scheme == 'file') ? path : Uri.file(path).toString());
      }
      return chosen;
    } catch (_) {
      return [];
    }
  }
  Future<void> handlePermission(WebViewPermissionRequest request) async {
    try {
      final current = Uri.tryParse(await controller?.currentUrl() ?? '');
      final types = request.types;
      if (current == null || current.origin != home?.origin || types.isEmpty ||
          types.any((t) => t != WebViewPermissionResourceType.camera && t != WebViewPermissionResourceType.microphone)) {
        await request.deny(); return;
      }
      if (Platform.isIOS && request.platform is WebKitWebViewPermissionRequest) {
        // WebKit presents the origin-specific media permission prompt.
        await (request.platform as WebKitWebViewPermissionRequest).prompt(); return;
      }
      if (!Platform.isAndroid) { await request.deny(); return; }
      final permissions = [
        if (types.contains(WebViewPermissionResourceType.microphone)) Permission.microphone,
        if (types.contains(WebViewPermissionResourceType.camera)) Permission.camera,
      ];
      final statuses = await permissions.request();
      final after = Uri.tryParse(await controller?.currentUrl() ?? '');
      if (mounted && after != null && after.origin == home?.origin && statuses.values.every((s) => s.isGranted)) {
        await request.grant();
      } else {
        await request.deny();
      }
    } catch (_) { await request.deny(); }
  }
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) checkUpdate();
    // Avoid continuing capture in the background.
    if (state == AppLifecycleState.paused) {
      controller?.runJavaScript('window.dispatchEvent(new Event("pagehide"))').catchError((Object _) {});
    }
  }
  @override
  void dispose() { timer?.cancel(); WidgetsBinding.instance.removeObserver(this); super.dispose(); }
  Future<void> checkUpdate({bool manual = false}) async {
    if (checking || home == null) return;
    checking = true;
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 6);
    String message = 'No new update found';
    try {
      final info = await PackageInfo.fromPlatform();
      installed = info.version;
      final req = await client.getUrl(home!.resolve('/api/mobile/releases'));
      req.followRedirects = false;
      final res = await req.close().timeout(const Duration(seconds: 8));
      if (res.statusCode != 200) throw Exception('Unavailable');
      final data = jsonDecode(await res.transform(utf8.decoder).join().timeout(const Duration(seconds: 8))) as Map<String,dynamic>;
      if (data['status'] != 'ok') throw Exception('Unavailable');
      final item = data[Platform.isAndroid ? 'android' : 'ios'];
      Uri? link; String? version;
      if (item is Map && item['version'] is String && item['url'] is String) {
        final v = item['version'] as String;
        final u = Uri.tryParse(item['url'] as String);
        final allowed = u != null && u.scheme == 'https' && u.userInfo.isEmpty && !u.hasPort &&
          (Platform.isAndroid ? releaseRepo.isNotEmpty && u.host == 'github.com' && u.path == '/$releaseRepo/releases/download/v$v/Hugo-Lie-Detector.apk'
              : ['apps.apple.com','testflight.apple.com'].contains(u.host));
        if (allowed && newerVersion(v, installed)) { link = u; version = v; message = 'New update available: $v'; }
      }
      if (mounted) setState(() { updateUrl = link; updateVersion = version; });
    } catch (_) { message = 'Could not check updates. Try again later.'; }
    finally { client.close(force: true); checking = false; }
    if (manual && mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }
  Future<void> openUpdate() async {
    final u = updateUrl;
    if (u == null || !mounted) return;
    final proceed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: const Text('Open app update?'),
      content: const Text('Save your interview and finish any recording before leaving the app.'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Later')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Continue')),
      ],
    ));
    if (proceed != true || !mounted) return;
    if (!await launchUrl(u, mode: LaunchMode.externalApplication) && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not open update link.')));
    }
  }
  Future<void> reload() async {
    if (controller == null || home == null) return;
    setState(() {error = null; progress = 0;});
    await controller!.loadRequest(home!);
  }
  Future<void> openBrowser() async {
    final uri = home;
    if (uri != null) await launchUrl(uri, mode: LaunchMode.externalApplication);
  }
  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xff0b1222),
    body: SafeArea(child: Column(children: [
      if (updateUrl != null) Material(color: const Color(0xff233d72),child: ListTile(
        dense: true, leading: const Icon(Icons.system_update), title: Text('New update available · $updateVersion'),
        trailing: TextButton(onPressed: openUpdate,child: Text(Platform.isAndroid?'Download':'Update')),
      )),
      if (progress < 100 && controller != null && error == null) LinearProgressIndicator(value: progress / 100),
      Expanded(child: error != null || controller == null
        ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.cloud_off, size: 44), const SizedBox(height: 12),
          Text(error ?? 'Workspace unavailable', textAlign: TextAlign.center),
          if (controller != null) ...[const SizedBox(height: 15), FilledButton(onPressed: reload, child: const Text('Retry'))],
        ])))
        : WebViewWidget(controller: controller!)),
      SizedBox(height: 34, child: Row(mainAxisAlignment: MainAxisAlignment.center,children: [
        TextButton(onPressed: home == null?null:()=>checkUpdate(manual:true),child: Text(installed.isEmpty?'Check updates':'Updates · v$installed',style:const TextStyle(fontSize:11))),
        TextButton(onPressed: home == null?null:openBrowser,child: const Text('Open in browser',style:TextStyle(fontSize:11))),
      ])),
    ])),
  );
}
