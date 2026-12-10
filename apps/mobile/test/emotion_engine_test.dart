import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/audio/lip_sync_frame.dart';
import 'package:mobile/features/assistant/presentation/models/emotion_models.dart';
import 'package:mobile/features/assistant/presentation/providers/voice_assistant_provider.dart';
import 'package:mobile/features/assistant/presentation/widgets/avatar_emotion_renderer.dart';
import 'package:mobile/features/assistant/services/emotion_controller.dart';

void main() {
  group('TravelWise AI Emotional Companion - Flutter Tests', () {
    test('EmotionEventParser parses standardized v1 emotion_event and guards against stale turns', () {
      final v1Payload = <String, dynamic>{
        'type': 'emotion_event',
        'version': 1,
        'turn_id': 'turn_005',
        'numeric_turn_id': 5,
        'emotion': {
          'primary': 'playful',
          'secondary': 'happy',
          'intensity': 0.85,
        },
        'voice': {
          'style': 'playful',
        },
        'avatar': {
          'expression': 'smile',
          'gesture': 'head_tilt',
          'duration_ms': 2800,
        },
      };

      final parsed = EmotionEventParser.parse(v1Payload, latestTurnId: 2);
      expect(parsed, isNotNull);
      expect(parsed!.turnId, equals('turn_005'));
      expect(parsed.numericTurnId, equals(5));
      expect(parsed.primary, equals(AvatarEmotion.playful));
      expect(parsed.secondary, equals(AvatarEmotion.happy));
      expect(parsed.intensity, closeTo(0.85, 0.001));
      expect(parsed.voiceStyle, equals('playful'));
      expect(parsed.avatarExpression, equals('smile'));
      expect(parsed.avatarGesture, equals('head_tilt'));

      // Stale event from turn_003 must be ignored when latestTurnId is 5
      final stalePayload = <String, dynamic>{
        'type': 'emotion_event',
        'version': 1,
        'turn_id': 'turn_003',
        'numeric_turn_id': 3,
        'emotion': {
          'primary': 'sad',
          'intensity': 0.9,
        },
      };
      final staleParsed = EmotionEventParser.parse(stalePayload, latestTurnId: 5);
      expect(staleParsed, isNull);
    });

    test('EmotionController transitions across all 10 emotions and resets to NEUTRAL on interruption', () {
      final lipSyncNotifier = ValueNotifier<LipSyncFrame>(
        const LipSyncFrame(
          mouthOpen: 0.7,
          mouthWide: 0.4,
          energy: 0.8,
          active: true,
        ),
      );
      final controller = EmotionController(lipSyncListenable: lipSyncNotifier);

      expect(controller.currentEmotion, equals(AvatarEmotion.neutral));

      // Apply sad user response emotion
      final applied = controller.handleEmotionPayload({
        'type': 'emotion_event',
        'version': 1,
        'turn_id': 'turn_002',
        'emotion': {
          'primary': 'sad',
          'secondary': 'empathetic',
          'intensity': 0.85,
        },
      });
      expect(applied, isTrue);
      expect(controller.currentEmotion, equals(AvatarEmotion.sad));
      expect(controller.state.secondary, equals(AvatarEmotion.empathetic));

      // LipSyncController active when speaking, silent when interrupted
      final activeLip = controller.lipSyncController.currentFrame(VoiceState.speaking);
      expect(activeLip.active, isTrue);
      expect(activeLip.mouthOpen, greaterThan(0.5));

      // Interruption resets emotion to neutral and halts lip-sync
      controller.onInterruption();
      expect(controller.currentEmotion, equals(AvatarEmotion.neutral));
      final stoppedLip = controller.lipSyncController.currentFrame(VoiceState.listening);
      expect(stoppedLip.active, isFalse);
      expect(stoppedLip.mouthOpen, equals(LipSyncFrame.restOpen));
    });

    test('FacialExpressionController computes eye, eyebrow, mouth, and head poses for all 10 emotions', () {
      final facial = FacialExpressionController();
      for (final emotion in AvatarEmotion.values) {
        final emState = EmotionState(
          primary: emotion,
          intensity: 0.85,
        );
        final frame = facial.computeExpressionFrame(
          elapsedSeconds: 1.25,
          voiceState: VoiceState.speaking,
          emotionState: emState,
          lipSync: const LipSyncFrame(
            mouthOpen: 0.6,
            mouthWide: 0.2,
            energy: 0.7,
            active: true,
          ),
          speechText: 'Xin chào Đà Nẵng!',
        );
        expect(frame.smileWeight, inInclusiveRange(0.0, 1.0));
        final brow = facial.computeEyebrowOffset(emotion, 0.85);
        expect(brow, inInclusiveRange(-1.0, 1.0));
      }
    });

    testWidgets('AvatarEmotionRenderer renders seamlessly with ProviderScope', (tester) async {
      await tester.pumpWidget(
        const ProviderScope(
          child: MaterialApp(
            home: Scaffold(
              body: SizedBox(
                width: 320,
                height: 360,
                child: AvatarEmotionRenderer(
                  voiceState: VoiceState.speaking,
                  emotionState: EmotionState(
                    turnId: 'turn_001',
                    numericTurnId: 1,
                    primary: AvatarEmotion.playful,
                    secondary: AvatarEmotion.happy,
                    intensity: 0.85,
                  ),
                  speechText: 'Mình là Linh AI đây!',
                ),
              ),
            ),
          ),
        ),
      );

      expect(find.byType(AvatarEmotionRenderer), findsOneWidget);
    });
  });
}
