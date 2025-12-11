"""
Adaptive Card templates for Microsoft Teams.

These templates define the visual representation of ticket forms,
status cards, and notifications in Teams.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime


class AdaptiveCardBuilder:
    """Builder for creating Adaptive Cards."""

    @staticmethod
    def create_ticket_form(
        categories: List[Dict[str, Any]],
        priorities: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Create the ticket creation form card.

        Args:
            categories: List of ITIL categories
            priorities: Optional list of priorities

        Returns:
            Adaptive Card JSON
        """
        category_choices = [
            {"title": cat.get("completename") or cat["name"], "value": str(cat["id"])}
            for cat in categories
        ]

        priority_choices = priorities or [
            {"title": "Very Low", "value": "1"},
            {"title": "Low", "value": "2"},
            {"title": "Medium", "value": "3"},
            {"title": "High", "value": "4"},
            {"title": "Very High", "value": "5"},
        ]

        type_choices = [
            {"title": "Incident", "value": "1"},
            {"title": "Request", "value": "2"},
        ]

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [
                {
                    "type": "TextBlock",
                    "text": "Create Support Ticket",
                    "size": "Large",
                    "weight": "Bolder",
                    "color": "Accent"
                },
                {
                    "type": "TextBlock",
                    "text": "Fill out the form below to create a new support ticket.",
                    "wrap": True,
                    "spacing": "Small"
                },
                {
                    "type": "Container",
                    "separator": True,
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Ticket Type *",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.ChoiceSet",
                            "id": "ticketType",
                            "style": "expanded",
                            "value": "1",
                            "choices": type_choices
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Title *",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.Text",
                            "id": "ticketTitle",
                            "placeholder": "Brief description of your issue",
                            "isRequired": True,
                            "errorMessage": "Please enter a title"
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Description *",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.Text",
                            "id": "ticketDescription",
                            "placeholder": "Provide detailed information about your issue...",
                            "isMultiline": True,
                            "isRequired": True,
                            "errorMessage": "Please enter a description"
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Category *",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.ChoiceSet",
                            "id": "ticketCategory",
                            "style": "compact",
                            "placeholder": "Select a category",
                            "isRequired": True,
                            "choices": category_choices
                        }
                    ]
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Priority",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.ChoiceSet",
                            "id": "ticketPriority",
                            "style": "compact",
                            "value": "3",
                            "choices": priority_choices
                        }
                    ]
                }
            ],
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "Submit Ticket",
                    "style": "positive",
                    "data": {
                        "action": "createTicket"
                    }
                },
                {
                    "type": "Action.Submit",
                    "title": "Cancel",
                    "style": "destructive",
                    "data": {
                        "action": "cancel"
                    }
                }
            ]
        }

    @staticmethod
    def ticket_created_confirmation(
        ticket_id: int,
        title: str,
        status_name: str,
        assigned_user: Optional[str] = None,
        assigned_group: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create confirmation card after ticket creation.
        """
        assigned_to = assigned_user or assigned_group or "Pending Assignment"

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [
                {
                    "type": "Container",
                    "style": "good",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": "Ticket Created Successfully",
                            "size": "Medium",
                            "weight": "Bolder",
                            "color": "Good"
                        }
                    ]
                },
                {
                    "type": "FactSet",
                    "spacing": "Medium",
                    "facts": [
                        {"title": "Ticket #", "value": str(ticket_id)},
                        {"title": "Title", "value": title},
                        {"title": "Status", "value": status_name},
                        {"title": "Assigned To", "value": assigned_to}
                    ]
                },
                {
                    "type": "TextBlock",
                    "text": "You will receive notifications as your ticket progresses.",
                    "wrap": True,
                    "spacing": "Medium",
                    "isSubtle": True
                }
            ],
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "View Ticket",
                    "data": {
                        "action": "viewTicket",
                        "ticketId": ticket_id
                    }
                }
            ]
        }

    @staticmethod
    def ticket_detail_card(
        ticket: Dict[str, Any],
        followups: Optional[List[Dict[str, Any]]] = None,
        is_agent: bool = False,
    ) -> Dict[str, Any]:
        """
        Create detailed ticket view card.
        """
        # Status color mapping
        status_colors = {
            1: "Attention",  # New
            2: "Accent",     # Processing
            3: "Accent",     # Planned
            4: "Warning",    # Pending
            5: "Good",       # Solved
            6: "Default",    # Closed
        }

        status_color = status_colors.get(ticket["status"], "Default")

        # Priority color
        priority_colors = {
            1: "Default",
            2: "Default",
            3: "Accent",
            4: "Warning",
            5: "Attention",
            6: "Attention",
        }
        priority_color = priority_colors.get(ticket["priority"], "Default")

        # Build fact set
        facts = [
            {"title": "Ticket #", "value": str(ticket["id"])},
            {"title": "Status", "value": ticket["status_name"]},
            {"title": "Priority", "value": ticket["priority_name"]},
        ]

        if ticket.get("category_name"):
            facts.append({"title": "Category", "value": ticket["category_name"]})

        if ticket.get("requesters"):
            requester = ticket["requesters"][0].get("name", "Unknown")
            facts.append({"title": "Requester", "value": requester})

        if ticket.get("assigned_users"):
            assigned = ticket["assigned_users"][0].get("name", "Unassigned")
            facts.append({"title": "Assigned To", "value": assigned})
        elif ticket.get("assigned_groups"):
            group = ticket["assigned_groups"][0].get("name", "")
            facts.append({"title": "Assigned Group", "value": group})

        facts.append({"title": "Created", "value": ticket.get("date_creation", "")[:10]})

        body = [
            {
                "type": "Container",
                "style": "emphasis",
                "items": [
                    {
                        "type": "TextBlock",
                        "text": f"Ticket #{ticket['id']}",
                        "size": "Medium",
                        "weight": "Bolder",
                        "color": status_color
                    },
                    {
                        "type": "TextBlock",
                        "text": ticket["name"],
                        "wrap": True,
                        "weight": "Bolder"
                    }
                ]
            },
            {
                "type": "FactSet",
                "spacing": "Medium",
                "facts": facts
            },
            {
                "type": "Container",
                "spacing": "Medium",
                "items": [
                    {
                        "type": "TextBlock",
                        "text": "Description",
                        "weight": "Bolder"
                    },
                    {
                        "type": "TextBlock",
                        "text": ticket.get("content", "")[:500] + ("..." if len(ticket.get("content", "")) > 500 else ""),
                        "wrap": True,
                        "isSubtle": True
                    }
                ]
            }
        ]

        # Add recent followups if available
        if followups:
            followup_items = [
                {
                    "type": "TextBlock",
                    "text": "Recent Updates",
                    "weight": "Bolder",
                    "spacing": "Medium",
                    "separator": True
                }
            ]

            for fu in followups[:3]:
                followup_items.append({
                    "type": "Container",
                    "spacing": "Small",
                    "items": [
                        {
                            "type": "TextBlock",
                            "text": fu.get("date", "")[:16],
                            "size": "Small",
                            "isSubtle": True
                        },
                        {
                            "type": "TextBlock",
                            "text": fu.get("content", "")[:200],
                            "wrap": True,
                            "size": "Small"
                        }
                    ]
                })

            body.extend(followup_items)

        # Actions based on user role and ticket status
        actions = []

        # Agents can change status
        if is_agent and ticket["status"] not in [5, 6]:
            actions.append({
                "type": "Action.ShowCard",
                "title": "Change Status",
                "card": {
                    "type": "AdaptiveCard",
                    "body": [
                        {
                            "type": "Input.ChoiceSet",
                            "id": "newStatus",
                            "style": "compact",
                            "choices": [
                                {"title": "Processing", "value": "2"},
                                {"title": "Pending", "value": "4"},
                                {"title": "Solved", "value": "5"},
                            ]
                        },
                        {
                            "type": "Input.Text",
                            "id": "statusComment",
                            "placeholder": "Add a comment (optional)",
                            "isMultiline": True
                        }
                    ],
                    "actions": [
                        {
                            "type": "Action.Submit",
                            "title": "Update",
                            "data": {
                                "action": "changeStatus",
                                "ticketId": ticket["id"]
                            }
                        }
                    ]
                }
            })

        # Add comment action (both users and agents)
        if ticket["status"] not in [6]:  # Not closed
            actions.append({
                "type": "Action.ShowCard",
                "title": "Add Comment",
                "card": {
                    "type": "AdaptiveCard",
                    "body": [
                        {
                            "type": "Input.Text",
                            "id": "commentText",
                            "placeholder": "Enter your comment...",
                            "isMultiline": True,
                            "isRequired": True
                        }
                    ],
                    "actions": [
                        {
                            "type": "Action.Submit",
                            "title": "Submit",
                            "data": {
                                "action": "addComment",
                                "ticketId": ticket["id"]
                            }
                        }
                    ]
                }
            })

        # Close ticket (agents only)
        if is_agent and ticket["status"] not in [5, 6]:
            actions.append({
                "type": "Action.ShowCard",
                "title": "Close Ticket",
                "card": {
                    "type": "AdaptiveCard",
                    "body": [
                        {
                            "type": "TextBlock",
                            "text": "Solution *",
                            "weight": "Bolder"
                        },
                        {
                            "type": "Input.Text",
                            "id": "solutionText",
                            "placeholder": "Describe the solution...",
                            "isMultiline": True,
                            "isRequired": True
                        }
                    ],
                    "actions": [
                        {
                            "type": "Action.Submit",
                            "title": "Close Ticket",
                            "style": "positive",
                            "data": {
                                "action": "closeTicket",
                                "ticketId": ticket["id"]
                            }
                        }
                    ]
                }
            })

        # Refresh action
        actions.append({
            "type": "Action.Submit",
            "title": "Refresh",
            "data": {
                "action": "viewTicket",
                "ticketId": ticket["id"]
            }
        })

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": body,
            "actions": actions
        }

    @staticmethod
    def ticket_list_card(
        tickets: List[Dict[str, Any]],
        title: str = "Your Tickets",
        empty_message: str = "No tickets found.",
    ) -> Dict[str, Any]:
        """
        Create a card showing list of tickets.
        """
        if not tickets:
            return {
                "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                "type": "AdaptiveCard",
                "version": "1.4",
                "body": [
                    {
                        "type": "TextBlock",
                        "text": title,
                        "size": "Medium",
                        "weight": "Bolder"
                    },
                    {
                        "type": "TextBlock",
                        "text": empty_message,
                        "wrap": True,
                        "isSubtle": True
                    }
                ]
            }

        # Status emoji mapping
        status_emoji = {
            1: "🆕",  # New
            2: "🔧",  # Processing
            3: "📅",  # Planned
            4: "⏳",  # Pending
            5: "✅",  # Solved
            6: "🔒",  # Closed
        }

        body = [
            {
                "type": "TextBlock",
                "text": title,
                "size": "Medium",
                "weight": "Bolder"
            },
            {
                "type": "TextBlock",
                "text": f"Showing {len(tickets)} ticket(s)",
                "isSubtle": True,
                "spacing": "Small"
            }
        ]

        for ticket in tickets[:10]:  # Limit to 10
            emoji = status_emoji.get(ticket["status"], "📋")
            body.append({
                "type": "Container",
                "separator": True,
                "spacing": "Medium",
                "selectAction": {
                    "type": "Action.Submit",
                    "data": {
                        "action": "viewTicket",
                        "ticketId": ticket["id"]
                    }
                },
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
                                        "text": f"#{ticket['id']}",
                                        "weight": "Bolder",
                                        "color": "Accent"
                                    }
                                ]
                            },
                            {
                                "type": "Column",
                                "width": "stretch",
                                "items": [
                                    {
                                        "type": "TextBlock",
                                        "text": ticket["name"][:50] + ("..." if len(ticket["name"]) > 50 else ""),
                                        "wrap": True
                                    }
                                ]
                            },
                            {
                                "type": "Column",
                                "width": "auto",
                                "items": [
                                    {
                                        "type": "TextBlock",
                                        "text": f"{emoji} {ticket['status_name']}",
                                        "size": "Small"
                                    }
                                ]
                            }
                        ]
                    }
                ]
            })

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": body,
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "Create New Ticket",
                    "data": {"action": "showCreateForm"}
                },
                {
                    "type": "Action.Submit",
                    "title": "Refresh",
                    "data": {"action": "listTickets"}
                }
            ]
        }

    @staticmethod
    def notification_card(
        notification_type: str,
        ticket_id: int,
        ticket_title: str,
        message: str,
        details: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Create a notification card for proactive messages.

        Args:
            notification_type: Type of notification (created, assigned, comment, status, closed)
            ticket_id: Ticket ID
            ticket_title: Ticket title
            message: Notification message
            details: Additional details to show

        Returns:
            Adaptive Card JSON
        """
        # Type-specific styling
        type_config = {
            "created": {"color": "Good", "icon": "🎫", "title": "Ticket Created"},
            "assigned": {"color": "Accent", "icon": "👤", "title": "Ticket Assigned"},
            "comment": {"color": "Default", "icon": "💬", "title": "New Comment"},
            "status": {"color": "Warning", "icon": "🔄", "title": "Status Changed"},
            "closed": {"color": "Good", "icon": "✅", "title": "Ticket Closed"},
        }

        config = type_config.get(notification_type, type_config["status"])

        body = [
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
                                        "text": config["icon"],
                                        "size": "Large"
                                    }
                                ]
                            },
                            {
                                "type": "Column",
                                "width": "stretch",
                                "items": [
                                    {
                                        "type": "TextBlock",
                                        "text": config["title"],
                                        "weight": "Bolder",
                                        "color": config["color"]
                                    },
                                    {
                                        "type": "TextBlock",
                                        "text": f"Ticket #{ticket_id}",
                                        "size": "Small",
                                        "isSubtle": True
                                    }
                                ]
                            }
                        ]
                    }
                ]
            },
            {
                "type": "TextBlock",
                "text": ticket_title,
                "wrap": True,
                "weight": "Bolder",
                "spacing": "Medium"
            },
            {
                "type": "TextBlock",
                "text": message,
                "wrap": True,
                "spacing": "Small"
            }
        ]

        if details:
            facts = [{"title": k, "value": v} for k, v in details.items()]
            body.append({
                "type": "FactSet",
                "spacing": "Medium",
                "facts": facts
            })

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": body,
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "View Ticket",
                    "data": {
                        "action": "viewTicket",
                        "ticketId": ticket_id
                    }
                }
            ]
        }

    @staticmethod
    def agent_dashboard_card(
        tickets: List[Dict[str, Any]],
        agent_name: str,
        stats: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Any]:
        """
        Create agent dashboard card with assigned tickets.
        """
        if stats is None:
            stats = {
                "total": len(tickets),
                "new": sum(1 for t in tickets if t["status"] == 1),
                "in_progress": sum(1 for t in tickets if t["status"] in [2, 3]),
                "pending": sum(1 for t in tickets if t["status"] == 4),
            }

        body = [
            {
                "type": "TextBlock",
                "text": f"Agent Dashboard",
                "size": "Large",
                "weight": "Bolder"
            },
            {
                "type": "TextBlock",
                "text": f"Welcome, {agent_name}",
                "isSubtle": True
            },
            {
                "type": "ColumnSet",
                "spacing": "Medium",
                "columns": [
                    {
                        "type": "Column",
                        "width": "1",
                        "items": [
                            {"type": "TextBlock", "text": str(stats["total"]), "size": "ExtraLarge", "weight": "Bolder", "horizontalAlignment": "Center"},
                            {"type": "TextBlock", "text": "Total", "size": "Small", "horizontalAlignment": "Center", "isSubtle": True}
                        ]
                    },
                    {
                        "type": "Column",
                        "width": "1",
                        "items": [
                            {"type": "TextBlock", "text": str(stats["new"]), "size": "ExtraLarge", "weight": "Bolder", "color": "Attention", "horizontalAlignment": "Center"},
                            {"type": "TextBlock", "text": "New", "size": "Small", "horizontalAlignment": "Center", "isSubtle": True}
                        ]
                    },
                    {
                        "type": "Column",
                        "width": "1",
                        "items": [
                            {"type": "TextBlock", "text": str(stats["in_progress"]), "size": "ExtraLarge", "weight": "Bolder", "color": "Accent", "horizontalAlignment": "Center"},
                            {"type": "TextBlock", "text": "In Progress", "size": "Small", "horizontalAlignment": "Center", "isSubtle": True}
                        ]
                    },
                    {
                        "type": "Column",
                        "width": "1",
                        "items": [
                            {"type": "TextBlock", "text": str(stats["pending"]), "size": "ExtraLarge", "weight": "Bolder", "color": "Warning", "horizontalAlignment": "Center"},
                            {"type": "TextBlock", "text": "Pending", "size": "Small", "horizontalAlignment": "Center", "isSubtle": True}
                        ]
                    }
                ]
            }
        ]

        # Add ticket list
        if tickets:
            body.append({
                "type": "TextBlock",
                "text": "Assigned Tickets",
                "weight": "Bolder",
                "spacing": "Large",
                "separator": True
            })

            for ticket in tickets[:5]:
                priority_color = "Attention" if ticket["priority"] >= 4 else "Default"
                body.append({
                    "type": "Container",
                    "spacing": "Small",
                    "selectAction": {
                        "type": "Action.Submit",
                        "data": {"action": "viewTicket", "ticketId": ticket["id"]}
                    },
                    "items": [
                        {
                            "type": "ColumnSet",
                            "columns": [
                                {
                                    "type": "Column",
                                    "width": "auto",
                                    "items": [
                                        {"type": "TextBlock", "text": f"#{ticket['id']}", "weight": "Bolder", "color": "Accent"}
                                    ]
                                },
                                {
                                    "type": "Column",
                                    "width": "stretch",
                                    "items": [
                                        {"type": "TextBlock", "text": ticket["name"][:40], "wrap": True}
                                    ]
                                },
                                {
                                    "type": "Column",
                                    "width": "auto",
                                    "items": [
                                        {"type": "TextBlock", "text": ticket["priority_name"], "size": "Small", "color": priority_color}
                                    ]
                                }
                            ]
                        }
                    ]
                })

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": body,
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "View All Tickets",
                    "data": {"action": "listAgentTickets"}
                },
                {
                    "type": "Action.Submit",
                    "title": "Refresh",
                    "data": {"action": "showDashboard"}
                }
            ]
        }

    @staticmethod
    def error_card(
        title: str = "Error",
        message: str = "An error occurred",
        details: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create an error notification card."""
        body = [
            {
                "type": "TextBlock",
                "text": f"❌ {title}",
                "color": "Attention",
                "weight": "Bolder"
            },
            {
                "type": "TextBlock",
                "text": message,
                "wrap": True
            }
        ]

        if details:
            body.append({
                "type": "TextBlock",
                "text": details,
                "wrap": True,
                "isSubtle": True,
                "size": "Small"
            })

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": body
        }

    @staticmethod
    def welcome_card() -> Dict[str, Any]:
        """Create welcome card for new users."""
        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [
                {
                    "type": "TextBlock",
                    "text": "Welcome to GLPI Support Bot",
                    "size": "Large",
                    "weight": "Bolder"
                },
                {
                    "type": "TextBlock",
                    "text": "I can help you create and manage support tickets. Here's what you can do:",
                    "wrap": True,
                    "spacing": "Medium"
                },
                {
                    "type": "Container",
                    "spacing": "Medium",
                    "items": [
                        {"type": "TextBlock", "text": "• **Create ticket** - Open a new support ticket"},
                        {"type": "TextBlock", "text": "• **My tickets** - View your open tickets"},
                        {"type": "TextBlock", "text": "• **Ticket #123** - View a specific ticket"},
                        {"type": "TextBlock", "text": "• **Help** - Show this message again"}
                    ]
                }
            ],
            "actions": [
                {
                    "type": "Action.Submit",
                    "title": "Create Ticket",
                    "style": "positive",
                    "data": {"action": "showCreateForm"}
                },
                {
                    "type": "Action.Submit",
                    "title": "My Tickets",
                    "data": {"action": "listTickets"}
                }
            ]
        }
