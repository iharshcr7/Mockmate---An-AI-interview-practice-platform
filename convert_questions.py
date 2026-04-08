"""
Script to convert question.json to clean JSON format without comments
"""

import json
import re


def extract_questions_from_nested_structure(data):
    """Extract questions from the nested structure in question.json"""
    questions = []
    
    for item in data:
        if not isinstance(item, dict):
            continue
        
        # Skip meta objects
        if 'meta' in item:
            continue
        
        # Handle direct question format
        if 'question' in item and 'role' in item:
            questions.append({
                'role': item.get('role', 'Software Engineer'),
                'difficulty': item.get('difficulty', 'Intermediate'),
                'question': item.get('question', ''),
                'short_answer': item.get('short_answer', ''),
                'detailed_answer': item.get('detailed_answer', '')
            })
        
        # Handle nested data structure
        elif 'data' in item and 'role' in item:
            role = item['role']
            data_obj = item['data']
            
            for difficulty, questions_list in data_obj.items():
                # Normalize difficulty
                if difficulty == 'Beginner':
                    difficulty = 'Easy'
                
                for q_data in questions_list:
                    if isinstance(q_data, list) and len(q_data) >= 3:
                        # Format: [question, short_answer, detailed_answer]
                        questions.append({
                            'role': role,
                            'difficulty': difficulty,
                            'question': q_data[0],
                            'short_answer': q_data[1],
                            'detailed_answer': q_data[2]
                        })
    
    return questions


def remove_comments_from_json_string(json_string):
    """Remove // comments from JSON string"""
    lines = json_string.split('\n')
    cleaned_lines = []
    
    for line in lines:
        # Remove // comments
        if '//' in line:
            # Check if // is inside a string
            in_string = False
            quote_char = None
            cleaned_line = []
            i = 0
            while i < len(line):
                char = line[i]
                
                # Track if we're inside a string
                if char in ['"', "'"]:
                    if not in_string:
                        in_string = True
                        quote_char = char
                    elif char == quote_char and (i == 0 or line[i-1] != '\\'):
                        in_string = False
                        quote_char = None
                
                # If we find // outside a string, stop processing this line
                if not in_string and i < len(line) - 1 and line[i:i+2] == '//':
                    break
                
                cleaned_line.append(char)
                i += 1
            
            line = ''.join(cleaned_line).rstrip()
        
        if line.strip():
            cleaned_lines.append(line)
    
    return '\n'.join(cleaned_lines)


def main():
    """Convert question.json to questions_clean.json"""
    print("Converting question.json to clean format...")
    
    try:
        # Read the original file
        with open('question.json', 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Remove comments
        print("Removing comments...")
        cleaned_content = remove_comments_from_json_string(content)
        
        # Try to parse
        try:
            data = json.loads(cleaned_content)
        except json.JSONDecodeError as e:
            print(f"JSON parsing error: {e}")
            print("Attempting to fix common issues...")
            
            # Fix trailing commas
            cleaned_content = re.sub(r',(\s*[}\]])', r'\1', cleaned_content)
            data = json.loads(cleaned_content)
        
        # Extract questions
        print("Extracting questions...")
        questions = extract_questions_from_nested_structure(data)
        
        print(f"Found {len(questions)} questions")
        
        # Count by role and difficulty
        stats = {}
        for q in questions:
            role = q['role']
            diff = q['difficulty']
            if role not in stats:
                stats[role] = {}
            if diff not in stats[role]:
                stats[role][diff] = 0
            stats[role][diff] += 1
        
        print("\nQuestion distribution:")
        for role, difficulties in stats.items():
            print(f"\n{role}:")
            for diff, count in difficulties.items():
                print(f"  {diff}: {count} questions")
        
        # Write clean JSON
        print("\nWriting to questions_clean.json...")
        with open('questions_clean.json', 'w', encoding='utf-8') as f:
            json.dump(questions, f, indent=2, ensure_ascii=False)
        
        print("✓ Conversion complete!")
        print(f"Total questions: {len(questions)}")
        
    except FileNotFoundError:
        print("Error: question.json not found")
        print("Using the existing questions_clean.json file")
    except Exception as e:
        print(f"Error during conversion: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
