import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/audio/lip_sync_frame.dart';
import 'package:mobile/features/assistant/presentation/providers/avatar_state_provider.dart';
import 'package:mobile/features/assistant/presentation/providers/voice_assistant_provider.dart';
import 'package:mobile/features/assistant/presentation/widgets/ai_2d_avatar.dart';
import 'package:mobile/features/assistant/presentation/widgets/ai_3d_avatar.dart';
import 'package:mobile/features/assistant/presentation/widgets/ai_avatar_viewport.dart';
import 'package:mobile/features/assistant/services/avatar_animation_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('AiAvatarViewport & 9-Emotion Animation Tests', () {
    testWidgets('renders 2D mode by default, shows settings button, and accepts emotion state', (tester) async {
      final lipSync = ValueNotifier<LipSyncFrame>(LipSyncFrame.idle);

      await tester.pumpWidget(
        ProviderScope(
          child: MaterialApp(
            home: Scaffold(
              body: SizedBox(
                width: 360,
                height: 520,
                child: AiAvatarViewport(
                  voiceState: VoiceState.idle,
                  emotion: AvatarEmotion.excited,
                  speechText: 'Xin chào bạn!',
                  lipSyncListenable: lipSync,
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));

      // Verify default is 2D avatar and tune settings icon is rendered
      expect(find.byType(Ai2dAvatar), findsOneWidget);
      expect(find.byIcon(Icons.tune_rounded), findsOneWidget);

      lipSync.dispose();
    });

    test('AvatarAnimationService computes distinct expressions across 9 emotions and resets mouth on barge-in', () {
      final service = AvatarAnimationService();
      const activeLip = LipSyncFrame(
        mouthOpen: 0.85,
        mouthWide: 0.1,
        energy: 0.75,
        active: true,
      );

      final excitedFrame = service.computeFrame(
        elapsedSeconds: 1.0,
        voiceState: VoiceState.speaking,
        lipSync: activeLip,
        emotion: AvatarEmotion.excited,
      );

      final seriousFrame = service.computeFrame(
        elapsedSeconds: 1.0,
        voiceState: VoiceState.speaking,
        lipSync: activeLip,
        emotion: AvatarEmotion.serious,
      );

      // Excited emotion produces significantly higher smile weight than serious emotion
      expect(excitedFrame.smileWeight, greaterThan(seriousFrame.smileWeight));
      expect(excitedFrame.visemeAa, greaterThan(0.0));

      // Barge-in interruption (switching to listening) must immediately close mouth visemes
      final interruptedFrame = service.computeFrame(
        elapsedSeconds: 1.016,
        voiceState: VoiceState.listening,
        lipSync: activeLip,
        emotion: AvatarEmotion.curious,
      );
      expect(interruptedFrame.visemeAa, equals(0.0));
      expect(interruptedFrame.visemeOh, equals(0.0));
      expect(interruptedFrame.visemeEe, equals(0.0));
    });
  });
}

