"""
Adaptive Card templates for satisfaction surveys.
"""

from typing import Optional, Dict, Any


class SurveyCardBuilder:
    """Builder for survey Adaptive Cards."""

    @staticmethod
    def create_survey_card(
        ticket_id: int,
        ticket_title: str,
        agent_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create the satisfaction survey card.

        Args:
            ticket_id: GLPI ticket ID
            ticket_title: Ticket title
            agent_name: Name of agent who resolved the ticket

        Returns:
            Adaptive Card JSON
        """
        agent_text = f" by **{agent_name}**" if agent_name else ""

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [
                {
                    "type": "Container",
                    "style": "emphasis",
                    "items": [
                        {
                            "type": "ColumnSet",
                            "columns": [
                                {
                                    "type": "Column",
                                    "width": "auto",
                                    "items": [
                                        {
                                            "type": "TextBlock",
                                            "text": "⭐",
                                            "size": "ExtraLarge"
                                        }
                                    ]
                                },
                                {
                                    "type": "Column",
                                    "width": "stretch",
                                    "items": [
                                        {
                                            "type": "TextBlock",
                                            "text": "How was your support experience?",
                                            "weight": "Bolder",
                                            "size": "Medium"
                                        },
                                        {
                                            "type": "TextBlock",
                                            "text": f"Ticket #{ticket_id} has been resolved{agent_text}",
                                            "size": "Small",
                                            "isSubtle": True,
                                            "wrap": True
                                        }
                                    ]
                                }
                            ]
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": ticket_title,
                            "wrap": True,
                            "weight": "Bolder"
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Large",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Overall Satisfaction *",
                            "weight": "Bolder"
                        },
                        {
                            "type": "TextBlock",
                            "text": "Rate your overall experience",
                            "size": "Small",
                            "isSubtle": True
                        },
                        {
                            "type": "Input.ChoiceSet",
                            "id": "rating",
                            "style": "expanded",
                            "isRequired": True,
                            "choices": [
                                {"title": "⭐ Very Poor", "value": "1"},
                                {"title": "⭐⭐ Poor", "value": "2"},
                                {"title": "⭐⭐⭐ Average", "value": "3"},
                                {"title": "⭐⭐⭐⭐ Good", "value": "4"},
                                {"title": "⭐⭐⭐⭐⭐ Excellent", "value": "5"}
                            ]
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Resolution Quality",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.ChoiceSet",
                            "id": "resolutionSatisfaction",
                            "style": "compact",
                            "placeholder": "How satisfied are you with the solution?",
                            "choices": [
                                {"title": "1 - Not at all satisfied", "value": "1"},
                                {"title": "2 - Slightly satisfied", "value": "2"},
                                {"title": "3 - Moderately satisfied", "value": "3"},
                                {"title": "4 - Very satisfied", "value": "4"},
                                {"title": "5 - Completely satisfied", "value": "5"}
                            ]
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Response Time",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.ChoiceSet",
                            "id": "responseTimeSatisfaction",
                            "style": "compact",
                            "placeholder": "How was the response time?",
                            "choices": [
                                {"title": "1 - Much too slow", "value": "1"},
                                {"title": "2 - Somewhat slow", "value": "2"},
                                {"title": "3 - Acceptable", "value": "3"},
                                {"title": "4 - Fast", "value": "4"},
                                {"title": "5 - Very fast", "value": "5"}
                            ]
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Would you recommend our support?",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.Toggle",
                            "id": "wouldRecommend",
                            "title": "Yes, I would recommend",
                            "value": "true"
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Additional Comments",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.Text",
                            "id": "feedback",
                            "placeholder": "Share your thoughts (optional)...",
                            "isMultiline": True
                        }
                    ]
                }
            ],
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "Submit Feedback",
                    "style": "positive",
                    "data": {
                        "action": "submitSurvey",
                        "ticketId": ticket_id
                    }
                },
                {
                    "type": "Action.Submit",
                    "title": "Skip",
                    "style": "destructive",
                    "data": {
                        "action": "skipSurvey",
                        "ticketId": ticket_id
                    }
                }
            ]
        }

    @staticmethod
    def survey_thank_you_card(
        rating: int,
    ) -> Dict[str, Any]:
        """
        Create thank you card after survey submission.
        """
        if rating >= 4:
            emoji = "🎉"
            message = "We're glad you had a great experience!"
        elif rating == 3:
            emoji = "👍"
            message = "Thank you for your feedback. We'll work to improve!"
        else:
            emoji = "🙏"
            message = "We're sorry your experience wasn't better. We'll work hard to improve."

        stars = "⭐" * rating + "☆" * (5 - rating)

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [
                {
                    "type": "Container",
                    "style": "good" if rating >= 4 else "attention" if rating <= 2 else "default",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": f"{emoji} Thank You for Your Feedback!",
                            "weight": "Bolder",
                            "size": "Medium"
                        }
                    ]
                },
                {
                    "type": "TextBlock",
                    "text": f"Your rating: {stars}",
                    "spacing": "Medium"
                },
                {
                    "type": "TextBlock",
                    "text": message,
                    "wrap": True,
                    "spacing": "Small",
                    "isSubtle": True
                }
            ]
        }

    @staticmethod
    def quick_rating_card(
        ticket_id: int,
        ticket_title: str,
    ) -> Dict[str, Any]:
        """
        Create a simplified quick rating card.
        """
        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [
                {
                    "type": "TextBlock",
                    "text": f"How was your experience with Ticket #{ticket_id}?",
                    "wrap": True,
                    "weight": "Bolder"
                },
                {
                    "type": "TextBlock",
                    "text": ticket_title,
                    "wrap": True,
                    "size": "Small",
                    "isSubtle": True
                }
            ],
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "😞 1",
                    "data": {"action": "quickRating", "ticketId": ticket_id, "rating": 1}
                },
                {
                    "type": "Action.Submit",
                    "title": "😐 2",
                    "data": {"action": "quickRating", "ticketId": ticket_id, "rating": 2}
                },
                {
                    "type": "Action.Submit",
                    "title": "🙂 3",
                    "data": {"action": "quickRating", "ticketId": ticket_id, "rating": 3}
                },
                {
                    "type": "Action.Submit",
                    "title": "😊 4",
                    "data": {"action": "quickRating", "ticketId": ticket_id, "rating": 4}
                },
                {
                    "type": "Action.Submit",
                    "title": "😍 5",
                    "data": {"action": "quickRating", "ticketId": ticket_id, "rating": 5}
                }
            ]
        }
