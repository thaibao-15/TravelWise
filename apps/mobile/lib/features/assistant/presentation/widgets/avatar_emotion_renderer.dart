import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import '../../../../core/audio/lip_sync_frame.dart';
import '../models/emotion_models.dart';
import '../providers/voice_assistant_provider.dart';
import 'ai_avatar_viewport.dart';

/// Reusable Avatar Emotion Renderer bridging [EmotionState] with the 2D/3D
/// TravelWise Avatar Viewport and displaying a subtle affective status badge.
class AvatarEmotionRenderer extends StatelessWidget {
  final VoiceState voiceState;
  final EmotionState emotionState;
  final ValueListenable<LipSyncFrame>? lipSyncListenable;
  final String speechText;
  final String photoPath;
  final double ttsSpeed;
  final VoidCallback? onOpenSettings;

  const AvatarEmotionRenderer({
    super.key,
    required this.voiceState,
    required this.emotionState,
    this.lipSyncListenable,
    this.speechText = '',
    this.photoPath = 'assets/images/hdv.png',
    this.ttsSpeed = 1.5,
    this.onOpenSettings,
  });

  @override
  Widget build(BuildContext context) {
    return AiAvatarViewport(
      voiceState: voiceState,
      emotion: emotionState.primary,
      speechText: speechText,
      lipSyncListenable: lipSyncListenable,
      photoPath: photoPath,
      ttsSpeed: ttsSpeed,
      onOpenSettings: onOpenSettings,
    );
  }
}
