import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import '../../../core/audio/lip_sync_frame.dart';
import '../presentation/models/emotion_models.dart';
import '../presentation/providers/voice_assistant_provider.dart';
import 'avatar_animation_service.dart';

/// Computes eye, eyebrow, mouth, and head parameters for an [EmotionState].
class FacialExpressionController {
  final AvatarAnimationService _animationService = AvatarAnimationService();

  /// Computes a 60fps [AvatarFrameState] combining emotion intensity, head/eye/mouth
  /// targets, and phonetic lip-sync.
  AvatarFrameState computeExpressionFrame({
    required double elapsedSeconds,
    required VoiceState voiceState,
    required EmotionState emotionState,
    required LipSyncFrame lipSync,
    String speechText = '',
  }) {
    final base = _animationService.computeFrame(
      elapsedSeconds: elapsedSeconds,
      voiceState: voiceState,
      lipSync: lipSync,
      speechText: speechText,
      emotion: emotionState.primary,
    );

    final intensityScale = (0.5 + emotionState.intensity * 0.5).clamp(0.4, 1.15);
    return AvatarFrameState(
      headPitch: base.headPitch * intensityScale,
      headYaw: base.headYaw * intensityScale,
      headRoll: base.headRoll * intensityScale,
      blinkWeight: base.blinkWeight,
      visemeAa: base.visemeAa,
      visemeOh: base.visemeOh,
      visemeEe: base.visemeEe,
      smileWeight: (base.smileWeight * intensityScale).clamp(0.0, 1.0),
      chestBreath: base.chestBreath,
      chestPitch: base.chestPitch,
      chestRoll: base.chestRoll,
      leftArmPitch: base.leftArmPitch,
      leftArmRoll: base.leftArmRoll,
      leftArmYaw: base.leftArmYaw,
      leftForeArmPitch: base.leftForeArmPitch,
      leftForeArmYaw: base.leftForeArmYaw,
      rightArmPitch: base.rightArmPitch,
      rightArmRoll: base.rightArmRoll,
      rightArmYaw: base.rightArmYaw,
      rightForeArmPitch: base.rightForeArmPitch,
      rightForeArmYaw: base.rightForeArmYaw,
    );
  }

  /// Computes eyebrow elevation offset [-1.0..1.0] for 2D/3D expression overlays.
  double computeEyebrowOffset(AvatarEmotion emotion, double intensity) {
    switch (emotion) {
      case AvatarEmotion.surprised:
      case AvatarEmotion.excited:
        return 0.75 * intensity;
      case AvatarEmotion.curious:
      case AvatarEmotion.playful:
        return 0.45 * intensity;
      case AvatarEmotion.sad:
      case AvatarEmotion.empathetic:
        return -0.35 * intensity;
      case AvatarEmotion.concerned:
      case AvatarEmotion.serious:
        return -0.55 * intensity;
      case AvatarEmotion.happy:
      case AvatarEmotion.calm:
      case AvatarEmotion.storytelling:
      case AvatarEmotion.neutral:
        return 0.1 * intensity;
    }
  }

  void reset() {
    _animationService.reset();
  }
}

/// Manages real-time audio lip synchronization and immediate stop on barge-in.
class LipSyncController {
  final ValueListenable<LipSyncFrame>? sourceListenable;
  bool _isSpeaking = false;

  LipSyncController({this.sourceListenable});

  bool get isSpeaking => _isSpeaking;

  void updateVoiceState(VoiceState voiceState) {
    _isSpeaking = voiceState == VoiceState.speaking;
  }

  /// Immediately stops mouth movement on user interruption or audio stop.
  LipSyncFrame currentFrame(VoiceState voiceState) {
    updateVoiceState(voiceState);
    if (!_isSpeaking) {
      return LipSyncFrame.idle;
    }
    return sourceListenable?.value ?? LipSyncFrame.idle;
  }

  /// Fallback procedural syllable oscillation when audio energy frame is not active.
  double computeProceduralMouthOpen(double elapsedSeconds, VoiceState voiceState) {
    if (voiceState != VoiceState.speaking) return 0.0;
    return ((math.sin(elapsedSeconds * 14.0) + 1.0) * 0.35).clamp(0.0, 0.85);
  }
}

/// Central controller coordinating [EmotionState], [FacialExpressionController],
/// and [LipSyncController] with turn-id ordering and interruption resets.
class EmotionController extends ChangeNotifier {
  EmotionState _state = EmotionState.neutral();
  int _latestTurnId = 0;

  final FacialExpressionController facialController =
      FacialExpressionController();
  late final LipSyncController lipSyncController;

  EmotionController({ValueListenable<LipSyncFrame>? lipSyncListenable}) {
    lipSyncController = LipSyncController(sourceListenable: lipSyncListenable);
  }

  EmotionState get state => _state;
  AvatarEmotion get currentEmotion => _state.primary;
  int get latestTurnId => _latestTurnId;

  /// Applies an incoming Data Channel payload if valid and not stale.
  bool handleEmotionPayload(Map<String, dynamic> payload) {
    final parsed = EmotionEventParser.parse(
      payload,
      latestTurnId: _latestTurnId,
    );
    if (parsed == null) return false;

    if (parsed.numericTurnId > _latestTurnId) {
      _latestTurnId = parsed.numericTurnId;
    }
    _state = parsed;
    notifyListeners();
    return true;
  }

  /// Directly sets emotion state for a given turn.
  void setEmotion(
    AvatarEmotion primary, {
    AvatarEmotion? secondary,
    double intensity = 0.8,
    int? turnId,
  }) {
    if (turnId != null && turnId < _latestTurnId) {
      return;
    }
    if (turnId != null && turnId > _latestTurnId) {
      _latestTurnId = turnId;
    }
    _state = _state.copyWith(
      numericTurnId: _latestTurnId,
      turnId: 'turn_${_latestTurnId.toString().padLeft(3, '0')}',
      primary: primary,
      secondary: secondary,
      intensity: intensity,
    );
    notifyListeners();
  }

  /// Resets emotion to NEUTRAL immediately upon user barge-in interruption.
  void onInterruption() {
    _state = EmotionState.neutral(numericTurnId: _latestTurnId);
    facialController.reset();
    notifyListeners();
  }
}
