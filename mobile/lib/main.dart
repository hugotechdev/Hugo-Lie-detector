import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart'; // ignore: deprecated_member_use
import 'package:flutter/services.dart';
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
    debugShowCheckedModeBanner: false, title: 'HUGO Interview Intelligence',
    theme: ThemeData(useMaterial3: true, colorSchemeSeed: const Color(0xff8c8aef), brightness: Brightness.dark),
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
  String? error;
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
      ..setBackgroundColor(const Color(0xff00072c))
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
      ..addJavaScriptChannel('HugoApp', onMessageReceived: (message) => openDownload(message.message));
    if (Platform.isAndroid) {
      controller!.addJavaScriptChannel('HugoFiles', onMessageReceived: (message) => saveFile(message.message));
    }
    controller!.loadRequest(home!);
    final platform = controller?.platform;
    if (platform is AndroidWebViewController) {
      platform.setOnShowFileSelector(selectDocuments);
    }
    checkUpdate();
    timer = Timer.periodic(const Duration(minutes: 15), (_) => checkUpdate());
  }
  // The page asks for a single-use server link; the phone's browser saves the file.
  Future<void> openDownload(String path) async {
    if (home == null || !RegExp(r'^/dl/[A-Za-z0-9_-]{20,100}$').hasMatch(path)) return;
    if (!await launchUrl(home!.resolve(path), mode: LaunchMode.externalApplication) && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not open the download.')));
    }
  }
  // A recording arrives in pieces and goes to the phone's Downloads. The page waits for each answer.
  static const files = MethodChannel('hugo/files');
  Future<void> saveFile(String raw) async {
    var ok = false;
    var text = '';
    try {
      final current = Uri.tryParse(await controller?.currentUrl() ?? '');
      if (current == null || current.origin != home?.origin) return;
      final request = jsonDecode(raw) as Map<String, dynamic>;
      final op = request['op'] as String;
      if (!['begin', 'write', 'end', 'abort'].contains(op)) return;
      Object? arguments;
      if (op == 'begin') arguments = {'name': request['name'] as String, 'mime': request['mime'] as String};
      if (op == 'write') arguments = base64Decode(request['data'] as String);
      text = await files.invokeMethod<String>(op, arguments) ?? '';
      ok = true;
    } on PlatformException catch (e) {
      text = e.message ?? '';
    } catch (_) {
      text = '';
    }
    if (!mounted) return;
    await controller?.runJavaScript('window.hugoFilesReply && window.hugoFilesReply($ok, ${jsonEncode(text)})');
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
        // Checking a recording happens on the phone, so its size does not matter. Uploads are limited.
        final verifying = params.acceptTypes.any((type) => type.startsWith('video/'));
        if (!verifying && await file.length() > 20 * 1024 * 1024) {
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
  void dispose() {
    timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
  Future<void> checkUpdate() async {
    if (checking || home == null) return;
    checking = true;
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 6);
    try {
      final info = await PackageInfo.fromPlatform();
      final installed = info.version;
      final req = await client.getUrl(home!.resolve('/api/mobile/releases'));
      req.followRedirects = false;
      final res = await req.close().timeout(const Duration(seconds: 8));
      if (res.statusCode != 200) throw Exception('Unavailable');
      final data = jsonDecode(await res.transform(utf8.decoder).join().timeout(const Duration(seconds: 8))) as Map<String,dynamic>;
      if (data['status'] != 'ok') throw Exception('Unavailable');
      final item = data[Platform.isAndroid ? 'android' : 'ios'];
      Uri? link;
      if (item is Map && item['version'] is String && item['url'] is String) {
        final v = item['version'] as String;
        final u = Uri.tryParse(item['url'] as String);
        final allowed = u != null && u.scheme == 'https' && u.userInfo.isEmpty && !u.hasPort &&
          (Platform.isAndroid ? releaseRepo.isNotEmpty && u.host == 'github.com' && u.path == '/$releaseRepo/releases/download/v$v/Hugo-Lie-Detector.apk'
              : ['apps.apple.com','testflight.apple.com'].contains(u.host));
        if (allowed && newerVersion(v, installed)) {
          link = u;
        }
      }
      if (mounted) setState(() { updateUrl = link; });
    } catch (_) {
      // Preserve the last known update when the network is unavailable.
    } finally {
      client.close(force: true);
      checking = false;
    }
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
  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xff00072c),
    body: SafeArea(child: Column(children: [
      if (updateUrl != null) Material(color: const Color(0xff233d72),child: ListTile(
        dense: true, leading: const Icon(Icons.system_update), title: const Text('New update available'),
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
    ])),
  );
}
