# Teach KaiYou your preferences

Type `/teach response style = short with examples` in Chat. You can also type `Teach KaiYou: response style = short with examples` or `Remember my default beat tempo is 142 BPM`. The entry is saved locally in the selected profile without a model call.

Use `/preferences` to review what you saved. Teach the same name again to replace its value, or type `/forget preference response style` to remove it. Preference names are matched without regard to case. New chats and follow-ups use relevant saved values as defaults when your current request leaves a choice open.

To keep project documents searchable, [import the source files](../../kaiyou-app/docs/MARKDOWN.md). Recheck edits and remove outdated copies. A saved preference is a poor place to track a changing task queue.

Use `/remember <fact>` for other durable information about you. `/memories` lists those facts, and `/forget #id` removes one.

Preferences guide responses as text. They grant no permission to execute commands or code and do not retrain the model. Updating or deleting a preference changes what the assistant retrieves. The original messages remain in your chat transcript until the conversation is deleted.
