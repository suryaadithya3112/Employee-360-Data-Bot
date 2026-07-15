"""
CLI debug interface for the Employee Information Bot.

Useful for quickly testing Neo4j queries without starting the API server.
Run with:  python main.py
"""

from neo4j_service import Neo4jService

db = Neo4jService()

print("Employee Information Bot — CLI debug mode")
print("Type 'exit' or 'quit' to stop.\n")

while True:
    question = input("Ask a question: ").strip()

    if not question:
        continue

    if question.lower() in ("exit", "quit"):
        break

    question_lower = question.lower()

    if "tell me about" in question_lower:
        name = question[len("tell me about"):].strip()
        context = db.get_context_text(name)
        print(f"\n{context}" if context else "\nEmployee not found")

    elif "who works on" in question_lower:
        project = question[len("who works on"):].strip()
        employees = db.get_employees_by_project(project)
        print("\nEmployees:", employees if employees else "None found")

    elif "who works in" in question_lower:
        dept = question[len("who works in"):].strip()
        employees = db.get_employees_by_department(dept)
        print("\nEmployees:", employees if employees else "None found")

    elif "who reports to" in question_lower:
        manager = question[len("who reports to"):].strip()
        employees = db.get_employees_by_manager(manager)
        print("\nEmployees:", employees if employees else "None found")

    elif "who has" in question_lower and "skill" in question_lower:
        skill = question_lower.replace("who has", "").replace("skill", "").strip()
        employees = db.get_employees_by_skill(skill)
        print("\nEmployees:", employees if employees else "None found")

    else:
        print("\nUnrecognised question. Try:\n"
              "  tell me about <name>\n"
              "  who works in <department>\n"
              "  who works on <project>\n"
              "  who reports to <manager>\n"
              "  who has <skill> skill")

    print()

db.close()
