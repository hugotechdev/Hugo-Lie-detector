import 'package:flutter_test/flutter_test.dart';
import 'package:truth_intelligence_ai/main.dart';
void main() {
  test('numeric semantic version ordering', () {
    expect(newerVersion('3.10.0','3.9.0'), true);
    expect(newerVersion('3.3.0','3.3.0'), false);
    expect(newerVersion('2.9.9','3.3.0'), false);
    expect(newerVersion('3.3.1','3.3.0'), true);
    expect(newerVersion('3.4.0-beta','3.3.0'), false);
  });
}
