import 'package:flutter/material.dart';
import '../models/quiz_models.dart';

/// Reusable interactive Quiz UI card integrated into the TravelWise AI Companion.
///
/// Supports:
/// - Quiz invitation card (Accept / Reject)
/// - Question display with category & difficulty badges
/// - Multiple-choice options (A, B, C, D)
/// - Voice answer indicator
/// - Hint display & trigger
/// - Correct / incorrect feedback & explanation
/// - Score, streak & progress indicator
/// - Skip / Next question & Exit quiz
class CompanionQuizCard extends StatelessWidget {
  final QuizUiState quizState;
  final VoidCallback onAcceptInvitation;
  final VoidCallback onRejectInvitation;
  final ValueChanged<String> onSelectOption;
  final VoidCallback onRequestHint;
  final VoidCallback onSkipOrNext;
  final VoidCallback onExitQuiz;
  final VoidCallback onPlayAgain;

  const CompanionQuizCard({
    super.key,
    required this.quizState,
    required this.onAcceptInvitation,
    required this.onRejectInvitation,
    required this.onSelectOption,
    required this.onRequestHint,
    required this.onSkipOrNext,
    required this.onExitQuiz,
    required this.onPlayAgain,
  });

  @override
  Widget build(BuildContext context) {
    if (!quizState.isVisible) {
      return const SizedBox.shrink();
    }

    switch (quizState.stage) {
      case QuizUiStage.inviting:
        return _buildInvitationCard(context);
      case QuizUiStage.question:
      case QuizUiStage.showingResult:
        return _buildQuestionCard(context);
      case QuizUiStage.completed:
        return _buildCompletedCard(context);
      case QuizUiStage.idle:
        return const SizedBox.shrink();
    }
  }

  Widget _buildInvitationCard(BuildContext context) {
    return Container(
      key: const Key('quiz_invitation_card'),
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xFFF0F9FF), Color(0xFFE0F2FE)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFF7DD3FC), width: 1.2),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF0284C7).withValues(alpha: 0.1),
            blurRadius: 12,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                decoration: BoxDecoration(
                  color: const Color(0xFF0284C7),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(
                      Icons.videogame_asset_rounded,
                      size: 14,
                      color: Colors.white,
                    ),
                    const SizedBox(width: 5),
                    Text(
                      quizState.categoryName,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),
              const Spacer(),
              if (quizState.totalScore > 0)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: const Color(0xFFFEF3C7),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(
                    '⭐ ${quizState.totalScore} điểm',
                    style: const TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFFB45309),
                    ),
                  ),
                ),
              IconButton(
                icon: const Icon(Icons.close_rounded, size: 18),
                color: const Color(0xFF64748B),
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(),
                tooltip: 'Đóng',
                onPressed: onRejectInvitation,
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            quizState.invitationMessage ??
                'Thử tài đố vui du lịch 3 câu cực cuốn cùng Linh AI nhé! Bạn sẵn sàng chưa nè?',
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: Color(0xFF0F172A),
              height: 1.35,
            ),
          ),
          const SizedBox(height: 6),
          Row(
            children: const [
              Icon(Icons.mic_rounded, size: 13, color: Color(0xFF0284C7)),
              SizedBox(width: 4),
              Expanded(
                child: Text(
                  'Nói "Chơi luôn" hoặc "Để sau", hoặc chạm nút bên dưới',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w500,
                    color: Color(0xFF0369A1),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: ElevatedButton.icon(
                  key: const Key('quiz_accept_button'),
                  onPressed: onAcceptInvitation,
                  icon: const Icon(Icons.play_arrow_rounded, size: 17),
                  label: const Text(
                    'Chơi luôn!',
                    style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700),
                  ),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF0284C7),
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(vertical: 9),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(11),
                    ),
                    elevation: 0,
                  ),
                ),
              ),
              const SizedBox(width: 10),
              OutlinedButton(
                key: const Key('quiz_reject_button'),
                onPressed: onRejectInvitation,
                style: OutlinedButton.styleFrom(
                  foregroundColor: const Color(0xFF475569),
                  side: const BorderSide(color: Color(0xFFCBD5E1)),
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(11),
                  ),
                ),
                child: const Text(
                  'Để sau',
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildQuestionCard(BuildContext context) {
    final q = quizState.currentQuestion;
    if (q == null) return const SizedBox.shrink();

    final lastRes = quizState.lastResult;
    final progressValue = q.totalQuestions > 0
        ? (q.questionNumber / q.totalQuestions).clamp(0.0, 1.0)
        : 0.33;

    return Container(
      key: const Key('quiz_question_card'),
      width: double.infinity,
      padding: const EdgeInsets.all(13),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFBAE6FD), width: 1.2),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF0284C7).withValues(alpha: 0.08),
            blurRadius: 12,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          // 1. Header: Category, Progress, Score, Streak & Exit
          Row(
            children: [
              Flexible(
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: const Color(0xFFE0F2FE),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(
                    '${q.categoryName} • ${q.difficultyName}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 10.5,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFF0369A1),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 6),
              Text(
                'Câu ${q.questionNumber}/${q.totalQuestions}',
                key: const Key('quiz_progress_text'),
                style: const TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w800,
                  color: Color(0xFF0F172A),
                ),
              ),
              const Spacer(),
              if (quizState.currentStreak >= 2)
                Padding(
                  padding: const EdgeInsets.only(right: 6),
                  child: Text(
                    '🔥x${quizState.currentStreak}',
                    style: const TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w800,
                      color: Color(0xFFEA580C),
                    ),
                  ),
                ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2.5),
                decoration: BoxDecoration(
                  color: const Color(0xFFFEF3C7),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  '⭐ ${quizState.sessionScore}đ',
                  key: const Key('quiz_score_badge'),
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFFB45309),
                  ),
                ),
              ),
              const SizedBox(width: 6),
              InkWell(
                key: const Key('quiz_exit_button'),
                onTap: onExitQuiz,
                borderRadius: BorderRadius.circular(8),
                child: const Padding(
                  padding: EdgeInsets.all(3),
                  child: Icon(
                    Icons.close_rounded,
                    size: 17,
                    color: Color(0xFF64748B),
                  ),
                ),
              ),
            ],
          ),

          const SizedBox(height: 6),

          // Progress bar
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: progressValue,
              minHeight: 4,
              backgroundColor: const Color(0xFFE2E8F0),
              valueColor: const AlwaysStoppedAnimation<Color>(Color(0xFF0284C7)),
            ),
          ),

          const SizedBox(height: 8),

          // 2. Question Text
          Text(
            q.questionText,
            key: const Key('quiz_question_text'),
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: Color(0xFF0F172A),
              height: 1.35,
            ),
          ),

          const SizedBox(height: 8),

          // 3. Multiple-Choice Options
          if (q.options.isNotEmpty)
            ...q.options.map((opt) {
              final letter = opt.trim().isNotEmpty
                  ? opt.trim().substring(0, 1).toUpperCase()
                  : '';
              final isLocked = quizState.conversationPhase ==
                      QuizConversationPhase.processingAnswer ||
                  quizState.conversationPhase ==
                      QuizConversationPhase.aiResponding;
              final isCorrectChoice =
                  lastRes != null && lastRes.correctOption == letter;
              final isUserWrongChoice = lastRes != null &&
                  !lastRes.isCorrect &&
                  lastRes.userAnswer.trim().toUpperCase().startsWith(letter);

              Color bgColor = const Color(0xFFF8FAFC);
              Color borderColor = const Color(0xFFE2E8F0);
              Color textColor = const Color(0xFF1E293B);

              if (isCorrectChoice) {
                bgColor = const Color(0xFFECFDF5);
                borderColor = const Color(0xFF10B981);
                textColor = const Color(0xFF065F46);
              } else if (isUserWrongChoice) {
                bgColor = const Color(0xFFFEF2F2);
                borderColor = const Color(0xFFEF4444);
                textColor = const Color(0xFF991B1B);
              }

              return Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: InkWell(
                  key: Key('quiz_option_$letter'),
                  onTap: isLocked
                      ? null
                      : () => onSelectOption(letter.isNotEmpty ? letter : opt),
                  borderRadius: BorderRadius.circular(11),
                  child: Container(
                    width: double.infinity,
                    padding: const EdgeInsets.symmetric(
                      horizontal: 11,
                      vertical: 8,
                    ),
                    decoration: BoxDecoration(
                      color: bgColor,
                      borderRadius: BorderRadius.circular(11),
                      border: Border.all(color: borderColor),
                    ),
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(
                            opt,
                            style: TextStyle(
                              fontSize: 12.2,
                              fontWeight: FontWeight.w600,
                              color: textColor,
                            ),
                          ),
                        ),
                        if (isCorrectChoice)
                          const Icon(
                            Icons.check_circle_rounded,
                            size: 16,
                            color: Color(0xFF10B981),
                          ),
                      ],
                    ),
                  ),
                ),
              );
            }),

          // 4. Active Hint Box
          if (quizState.activeHint != null && quizState.activeHint!.isNotEmpty)
            Container(
              key: const Key('quiz_hint_banner'),
              width: double.infinity,
              margin: const EdgeInsets.only(top: 2, bottom: 6),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
              decoration: BoxDecoration(
                color: const Color(0xFFFFFBEB),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFFDE68A)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('💡 ', style: TextStyle(fontSize: 12)),
                  Expanded(
                    child: Text(
                      'Gợi ý: ${quizState.activeHint!}',
                      style: const TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w600,
                        color: Color(0xFF92400E),
                      ),
                    ),
                  ),
                ],
              ),
            ),

          // 5. Answer Result & Explanation Banner
          if (lastRes != null)
            Container(
              key: const Key('quiz_feedback_banner'),
              width: double.infinity,
              margin: const EdgeInsets.only(top: 2, bottom: 6),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: lastRes.isCorrect
                    ? const Color(0xFFECFDF5)
                    : const Color(0xFFFFF7ED),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(
                  color: lastRes.isCorrect
                      ? const Color(0xFFA7F3D0)
                      : const Color(0xFFFED7AA),
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    lastRes.isCorrect
                        ? '🎉 Chính xác! +${lastRes.pointsEarned} điểm'
                        : '💡 Đáp án đúng: ${lastRes.correctAnswerText}',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w800,
                      color: lastRes.isCorrect
                          ? const Color(0xFF065F46)
                          : const Color(0xFF9A3412),
                    ),
                  ),
                  if (lastRes.explanation.isNotEmpty) ...[
                    const SizedBox(height: 3),
                    Text(
                      lastRes.explanation,
                      style: const TextStyle(
                        fontSize: 11.2,
                        color: Color(0xFF334155),
                        height: 1.3,
                      ),
                    ),
                  ],
                ],
              ),
            ),

          // 5b. Clarification / Silence Reminder Banner (no spoilers)
          if (quizState.clarificationMessage != null &&
              quizState.clarificationMessage!.isNotEmpty)
            Container(
              key: const Key('quiz_clarification_banner'),
              width: double.infinity,
              margin: const EdgeInsets.only(top: 2, bottom: 6),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
              decoration: BoxDecoration(
                color: const Color(0xFFEFF6FF),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFF93C5FD)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(
                    Icons.hearing_rounded,
                    size: 14,
                    color: Color(0xFF2563EB),
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      quizState.clarificationMessage!,
                      style: const TextStyle(
                        fontSize: 11.4,
                        fontWeight: FontWeight.w600,
                        color: Color(0xFF1E40AF),
                      ),
                    ),
                  ),
                ],
              ),
            ),

          // 6. Hands-free Voice Answer Status & Quick Action Buttons
          Container(
            key: const Key('quiz_voice_status_banner'),
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
            decoration: BoxDecoration(
              color: _phaseBgColor(quizState.conversationPhase),
              borderRadius: BorderRadius.circular(9),
            ),
            child: Row(
              children: [
                Icon(
                  _phaseIcon(quizState.conversationPhase),
                  size: 13.5,
                  color: _phaseAccentColor(quizState.conversationPhase),
                ),
                const SizedBox(width: 5),
                Expanded(
                  child: Text(
                    quizState.conversationPhase.displayLabel,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 10.8,
                      fontWeight: FontWeight.w600,
                      color: _phaseAccentColor(quizState.conversationPhase),
                    ),
                  ),
                ),
                TextButton.icon(
                  key: const Key('quiz_hint_button'),
                  onPressed: onRequestHint,
                  icon: const Icon(Icons.lightbulb_outline_rounded, size: 14),
                  label: const Text(
                    'Gợi ý',
                    style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700),
                  ),
                  style: TextButton.styleFrom(
                    foregroundColor: const Color(0xFFD97706),
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    minimumSize: Size.zero,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                  ),
                ),
                const SizedBox(width: 4),
                TextButton.icon(
                  key: const Key('quiz_skip_button'),
                  onPressed: onSkipOrNext,
                  icon: const Icon(Icons.skip_next_rounded, size: 15),
                  label: const Text(
                    'Bỏ qua',
                    style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700),
                  ),
                  style: TextButton.styleFrom(
                    foregroundColor: const Color(0xFF0284C7),
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    minimumSize: Size.zero,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Color _phaseBgColor(QuizConversationPhase phase) {
    switch (phase) {
      case QuizConversationPhase.userSpeaking:
        return const Color(0xFFECFDF5);
      case QuizConversationPhase.processingAnswer:
        return const Color(0xFFF5F3FF);
      case QuizConversationPhase.waitingForUser:
        return const Color(0xFFF0F9FF);
      case QuizConversationPhase.aiSpeakingQuestion:
      case QuizConversationPhase.generatingQuestion:
      case QuizConversationPhase.aiResponding:
        return const Color(0xFFFFFBEB);
      case QuizConversationPhase.questionCompleted:
      case QuizConversationPhase.idle:
        return const Color(0xFFF8FAFC);
    }
  }

  Color _phaseAccentColor(QuizConversationPhase phase) {
    switch (phase) {
      case QuizConversationPhase.userSpeaking:
        return const Color(0xFF059669);
      case QuizConversationPhase.processingAnswer:
        return const Color(0xFF7C3AED);
      case QuizConversationPhase.waitingForUser:
        return const Color(0xFF0284C7);
      case QuizConversationPhase.aiSpeakingQuestion:
      case QuizConversationPhase.generatingQuestion:
      case QuizConversationPhase.aiResponding:
        return const Color(0xFFD97706);
      case QuizConversationPhase.questionCompleted:
      case QuizConversationPhase.idle:
        return const Color(0xFF64748B);
    }
  }

  IconData _phaseIcon(QuizConversationPhase phase) {
    switch (phase) {
      case QuizConversationPhase.userSpeaking:
        return Icons.graphic_eq_rounded;
      case QuizConversationPhase.processingAnswer:
        return Icons.auto_awesome;
      case QuizConversationPhase.waitingForUser:
        return Icons.mic_rounded;
      case QuizConversationPhase.aiSpeakingQuestion:
      case QuizConversationPhase.generatingQuestion:
      case QuizConversationPhase.aiResponding:
        return Icons.record_voice_over_rounded;
      case QuizConversationPhase.questionCompleted:
      case QuizConversationPhase.idle:
        return Icons.mic_rounded;
    }
  }

  Widget _buildCompletedCard(BuildContext context) {
    return Container(
      key: const Key('quiz_completed_card'),
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xFFECFDF5), Color(0xFFE0F2FE)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFF6EE7B7), width: 1.2),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              const Icon(Icons.emoji_events_rounded, color: Color(0xFFD97706), size: 22),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Hoàn thành • ${quizState.travelerLevel}',
                  style: const TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF065F46),
                  ),
                ),
              ),
              IconButton(
                icon: const Icon(Icons.close_rounded, size: 18),
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(),
                onPressed: onExitQuiz,
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            quizState.completionMessage ??
                'Chúc mừng bạn đã trả lời đúng ${quizState.correctCount}/${quizState.totalQuestions} câu và ghi được ${quizState.sessionScore} điểm (Tổng tích lũy: ${quizState.totalScore} điểm)!',
            style: const TextStyle(
              fontSize: 12.2,
              fontWeight: FontWeight.w600,
              color: Color(0xFF1E293B),
              height: 1.35,
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: ElevatedButton.icon(
                  key: const Key('quiz_play_again_button'),
                  onPressed: onPlayAgain,
                  icon: const Icon(Icons.replay_rounded, size: 16),
                  label: const Text(
                    'Chơi ván mới',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                  ),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF0D9488),
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(11),
                    ),
                    elevation: 0,
                  ),
                ),
              ),
              const SizedBox(width: 10),
              OutlinedButton(
                onPressed: onExitQuiz,
                style: OutlinedButton.styleFrom(
                  foregroundColor: const Color(0xFF475569),
                  side: const BorderSide(color: Color(0xFFCBD5E1)),
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(11),
                  ),
                ),
                child: const Text(
                  'Đóng',
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
