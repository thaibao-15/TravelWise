import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/assistant/presentation/models/quiz_models.dart';
import 'package:mobile/features/assistant/presentation/widgets/companion_quiz_card.dart';

void main() {
  group('CompanionQuizCard Widget Tests', () {
    testWidgets('renders quiz invitation card and triggers accept/reject callbacks',
        (tester) async {
      bool accepted = false;
      bool rejected = false;

      const state = QuizUiState(
        stage: QuizUiStage.inviting,
        categoryName: 'Ẩm Thực Bản Địa',
        invitationMessage: 'Bạn có muốn chơi đố vui ẩm thực Đà Nẵng không?',
        totalScore: 25,
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: CompanionQuizCard(
              quizState: state,
              onAcceptInvitation: () => accepted = true,
              onRejectInvitation: () => rejected = true,
              onSelectOption: (_) {},
              onRequestHint: () {},
              onSkipOrNext: () {},
              onExitQuiz: () {},
              onPlayAgain: () {},
            ),
          ),
        ),
      );

      expect(find.byKey(const Key('quiz_invitation_card')), findsOneWidget);
      expect(find.text('Ẩm Thực Bản Địa'), findsOneWidget);
      expect(find.textContaining('đố vui ẩm thực Đà Nẵng'), findsOneWidget);

      await tester.tap(find.byKey(const Key('quiz_accept_button')));
      expect(accepted, isTrue);

      await tester.tap(find.byKey(const Key('quiz_reject_button')));
      expect(rejected, isTrue);
    });

    testWidgets(
        'renders active question, multiple-choice options, hint, feedback, and action buttons',
        (tester) async {
      String? selectedOption;
      bool hintRequested = false;
      bool skipped = false;
      bool exited = false;

      final question = kLocalVerifiedQuestions.first;
      final state = QuizUiState(
        stage: QuizUiStage.showingResult,
        currentQuestion: question,
        sessionScore: 15,
        currentStreak: 2,
        activeHint: question.hint,
        lastResult: const QuizAnswerFeedback(
          userAnswer: 'C',
          isCorrect: true,
          correctOption: 'C',
          correctAnswerText: '21 giờ tối',
          pointsEarned: 15,
          bonusPoints: 5,
          explanation: 'Cầu Rồng phun lửa lúc 21h00 cuối tuần.',
        ),
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: CompanionQuizCard(
                quizState: state,
                onAcceptInvitation: () {},
                onRejectInvitation: () {},
                onSelectOption: (opt) => selectedOption = opt,
                onRequestHint: () => hintRequested = true,
                onSkipOrNext: () => skipped = true,
                onExitQuiz: () => exited = true,
                onPlayAgain: () {},
              ),
            ),
          ),
        ),
      );

      expect(find.byKey(const Key('quiz_question_card')), findsOneWidget);
      expect(find.byKey(const Key('quiz_progress_text')), findsOneWidget);
      expect(find.text('Câu 1/3'), findsOneWidget);
      expect(find.text('⭐ 15đ'), findsOneWidget);
      expect(find.text('🔥x2'), findsOneWidget);
      expect(find.byKey(const Key('quiz_hint_banner')), findsOneWidget);
      expect(find.byKey(const Key('quiz_feedback_banner')), findsOneWidget);

      await tester.tap(find.byKey(const Key('quiz_option_C')));
      expect(selectedOption, equals('C'));

      await tester.tap(find.byKey(const Key('quiz_hint_button')));
      expect(hintRequested, isTrue);

      await tester.tap(find.byKey(const Key('quiz_skip_button')));
      expect(skipped, isTrue);

      await tester.tap(find.byKey(const Key('quiz_exit_button')));
      expect(exited, isTrue);
    });

    testWidgets('renders quiz completed card with traveler level and play again',
        (tester) async {
      bool playAgainTapped = false;

      const state = QuizUiState(
        stage: QuizUiStage.completed,
        correctCount: 3,
        totalQuestions: 3,
        sessionScore: 40,
        totalScore: 40,
        travelerLevel: 'Thổ Địa Tập Sự 🧭',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: CompanionQuizCard(
              quizState: state,
              onAcceptInvitation: () {},
              onRejectInvitation: () {},
              onSelectOption: (_) {},
              onRequestHint: () {},
              onSkipOrNext: () {},
              onExitQuiz: () {},
              onPlayAgain: () => playAgainTapped = true,
            ),
          ),
        ),
      );

      expect(find.byKey(const Key('quiz_completed_card')), findsOneWidget);
      expect(find.textContaining('Thổ Địa Tập Sự'), findsOneWidget);

      await tester.tap(find.byKey(const Key('quiz_play_again_button')));
      expect(playAgainTapped, isTrue);
    });

    testWidgets(
        'renders all hands-free voice state banners and clarification prompt without revealing answer',
        (tester) async {
      final question = kLocalVerifiedQuestions.first;

      for (final entry in <QuizConversationPhase, String>{
        QuizConversationPhase.aiSpeakingQuestion: 'AI đang hỏi câu hỏi...',
        QuizConversationPhase.waitingForUser:
            'Đang chờ câu trả lời của bạn — nói tự do, không cần nhấn mic',
        QuizConversationPhase.userSpeaking: 'Đang lắng nghe giọng nói của bạn...',
        QuizConversationPhase.processingAnswer: 'Đang xử lý câu trả lời của bạn...',
        QuizConversationPhase.aiResponding: 'AI đang phản hồi...',
      }.entries) {
        final state = QuizUiState(
          stage: QuizUiStage.question,
          conversationPhase: entry.key,
          currentQuestion: question,
          clarificationMessage: entry.key == QuizConversationPhase.waitingForUser
              ? 'Mình nghe chưa rõ lắm, bạn nói lại đáp án nhé!'
              : null,
        );

        await tester.pumpWidget(
          MaterialApp(
            home: Scaffold(
              body: SingleChildScrollView(
                child: CompanionQuizCard(
                  quizState: state,
                  onAcceptInvitation: () {},
                  onRejectInvitation: () {},
                  onSelectOption: (_) {},
                  onRequestHint: () {},
                  onSkipOrNext: () {},
                  onExitQuiz: () {},
                  onPlayAgain: () {},
                ),
              ),
            ),
          ),
        );

        expect(find.byKey(const Key('quiz_voice_status_banner')), findsOneWidget);
        expect(find.text(entry.value), findsOneWidget);
        if (entry.key == QuizConversationPhase.waitingForUser) {
          expect(find.byKey(const Key('quiz_clarification_banner')), findsOneWidget);
        }
      }
    });
  });
}
