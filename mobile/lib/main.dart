import 'package:flutter/material.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

const configuredUrl = String.fromEnvironment('TIA_BACKEND_URL');
void main() => runApp(const TruthApp());

class TruthApp extends StatelessWidget {
  const TruthApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    title: 'Truth Intelligence AI',
    theme: ThemeData(useMaterial3: true, colorSchemeSeed: const Color(0xff137b7c), brightness: Brightness.light),
    darkTheme: ThemeData(useMaterial3: true, colorSchemeSeed: const Color(0xff137b7c), brightness: Brightness.dark),
    home: const Workspace(),
  );
}

class Workspace extends StatefulWidget {
  const Workspace({super.key});
  @override
  State<Workspace> createState() => _WorkspaceState();
}

class _WorkspaceState extends State<Workspace> {
  WebViewController? controller;
  Uri? home;
  int progress = 0;
  String? error;
  @override
  void initState() {
    super.initState();
    final uri = Uri.tryParse(configuredUrl);
    if (uri == null || uri.scheme != 'https' || uri.host.isEmpty || uri.userInfo.isNotEmpty || uri.hasQuery || uri.hasFragment) {
      error = 'Build configuration missing: set TIA_BACKEND_URL to the HTTPS Hugo Tech deployment.';
      return;
    }
    home = uri;
    controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(const Color(0xff10243a))
      ..setNavigationDelegate(NavigationDelegate(
        onProgress: (value) { if (mounted) setState(() => progress = value); },
        onPageStarted: (_) { if (mounted) setState(() => error = null); },
        onWebResourceError: (failure) { if (failure.isForMainFrame == true && mounted) setState(() => error = 'Server unavailable. Check your connection and try again.'); },
        onNavigationRequest: (request) {
          final target = Uri.tryParse(request.url);
          if (target == null || target.scheme != 'https' || target.origin != uri.origin) {
            return NavigationDecision.prevent;
          }
          return NavigationDecision.navigate;
        },
      ))
      ..loadRequest(uri);
  }
  Future<void> reload() async {
    final c = controller;
    final uri = home;
    if (c != null && uri != null) {
      setState(() {error = null;progress = 0;});
      await c.loadRequest(uri);
    }
  }
  Future<void> openBrowser() async {
    final uri = home;
    if (uri == null) return;
    if (!await launchUrl(uri, mode: LaunchMode.externalApplication) && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not open browser.')));
    }
  }
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Truth Intelligence AI', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 17)),
      actions: [
        IconButton(tooltip: 'Reload', onPressed: controller == null ? null : reload, icon: const Icon(Icons.refresh)),
        IconButton(tooltip: 'Open browser for camera, files and exports', onPressed: home == null ? null : openBrowser, icon: const Icon(Icons.open_in_browser)),
      ],
    ),
    body: SafeArea(child: Column(children: [
      if (progress < 100 && controller != null && error == null) LinearProgressIndicator(value: progress / 100),
      Expanded(child: error != null || controller == null
        ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.cloud_off, size: 44),
          const SizedBox(height: 12),
          Text(error ?? 'Workspace unavailable', textAlign: TextAlign.center),
          if (controller != null) ...[const SizedBox(height: 15), FilledButton(onPressed: reload, child: const Text('Retry'))],
        ])))
        : WebViewWidget(controller: controller!)),
    ])),
  );
}
