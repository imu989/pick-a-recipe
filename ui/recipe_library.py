"""Local recipe storage, independent of disposable job/history rows."""
import json
import logging


def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS saved_recipes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        history_id INTEGER UNIQUE,
        user_id TEXT,
        name TEXT NOT NULL,
        source_url TEXT NOT NULL,
        recipe_data TEXT NOT NULL,
        thumbnail_data TEXT,
        deleted_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.execute('CREATE INDEX IF NOT EXISTS saved_recipes_owner ON saved_recipes(user_id)')
    rows = conn.execute('''SELECT h.*, j.user_id AS owner FROM recipe_history h
        LEFT JOIN recipe_jobs j ON j.id=h.job_id
        WHERE h.status='success' AND h.recipe_data IS NOT NULL''').fetchall()
    for row in rows:
        try:
            recipe = json.loads(row['recipe_data'])
        except (ValueError, TypeError):
            continue
        if not isinstance(recipe, dict) or not recipe.get('name'):
            continue
        conn.execute('''INSERT OR IGNORE INTO saved_recipes
            (history_id,user_id,name,source_url,recipe_data,thumbnail_data,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?)''', (row['id'], row['owner'], recipe['name'], row['url'],
            json.dumps(recipe, ensure_ascii=False), row['thumbnail_data'], row['created_at'], row['created_at']))
    conn.commit()


def save_from_history(conn, history_id, job_id, url, recipe, thumbnail):
    owner = conn.execute('SELECT user_id FROM recipe_jobs WHERE id=?', (job_id,)).fetchone()
    conn.execute('''INSERT INTO saved_recipes
        (history_id,user_id,name,source_url,recipe_data,thumbnail_data) VALUES (?,?,?,?,?,?)''',
        (history_id, owner[0] if owner else None, recipe.get('name') or '名称未設定',
         url, json.dumps(recipe, ensure_ascii=False), thumbnail))


def register_routes(app, login_required, scope, get_db):
    from flask import request, jsonify
    from chef import apply_confirmed_recipe, Chef, RecipeEditError
    from config import config

    def access():
        user, admin = scope()
        return ('deleted_at IS NULL', []) if admin else ('deleted_at IS NULL AND user_id=?', [user])

    def decode(row):
        item = dict(row)
        item['recipe_data'] = json.loads(item['recipe_data'])
        return item

    @app.route('/api/recipes/regenerate-from-comment', methods=['POST'])
    @login_required
    def regenerate_from_comment():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error='レシピとコメントを確認してください'), 400
        comment = data.get('comment')
        recipe = data.get('recipe')
        if not isinstance(comment, str) or not comment.strip() or len(comment) > 20000:
            return jsonify(error='コメントを1〜20,000文字で入力してください'), 400
        if not isinstance(recipe, dict) or len(json.dumps(recipe, ensure_ascii=False)) > 64000:
            return jsonify(error='レシピの形式またはサイズを確認してください'), 400
        try:
            config.reload()
            regenerated = Chef(str(recipe.get('url') or ''), '', '').regenerate_from_comment(
                recipe, comment.strip())
        except Exception as exc:
            logging.getLogger(__name__).warning('Comment regeneration failed: %s', type(exc).__name__)
            return jsonify(error='コメントから再生成できませんでした。入力とAI設定を確認してください。'), 502
        return jsonify(recipe=regenerated)

    @app.route('/api/history/<int:history_id>', methods=['PATCH'])
    @login_required
    def update_history_recipe(history_id):
        user, admin = scope()
        query = '''SELECT h.recipe_data FROM recipe_history h
                   LEFT JOIN recipe_jobs j ON j.id=h.job_id
                   LEFT JOIN saved_recipes s ON s.history_id=h.id
                   WHERE h.id=? AND h.recipe_data IS NOT NULL'''
        params = [history_id]
        if not admin:
            if not user:
                return jsonify(error='レシピが見つかりません'), 404
            query += ' AND COALESCE(s.user_id,j.user_id)=?'
            params.append(user)
        with get_db() as conn:
            row = conn.execute(query, params).fetchone()
        if row is None:
            return jsonify(error='レシピが見つかりません'), 404
        try:
            recipe = apply_confirmed_recipe(json.loads(row['recipe_data']), request.get_json(silent=True))
        except (RecipeEditError, TypeError, ValueError):
            return jsonify(error='レシピ名と材料または手順を確認してください'), 400
        encoded = json.dumps(recipe, ensure_ascii=False)
        with get_db() as conn:
            updated = conn.execute('''UPDATE recipe_history SET recipe_name=?,recipe_data=?
                                      WHERE id=? AND recipe_data=?''',
                                   (recipe['name'], encoded, history_id, row['recipe_data']))
            if not updated.rowcount:
                return jsonify(error='レシピが更新されています。開き直してください。'), 409
            conn.commit()
        return jsonify(recipe=recipe)

    @app.route('/api/library', methods=['GET'])
    @login_required
    def library_list():
        where, params = access()
        search = request.args.get('search', '').strip()
        if search:
            where += ' AND (name LIKE ? OR recipe_data LIKE ?)'
            params += [f'%{search}%', f'%{search}%']
        limit = max(1, min(100, request.args.get('limit', 30, type=int)))
        offset = max(0, request.args.get('offset', 0, type=int))
        with get_db() as conn:
            total = conn.execute(f'SELECT COUNT(*) FROM saved_recipes WHERE {where}', params).fetchone()[0]
            rows = conn.execute(f'SELECT * FROM saved_recipes WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?',
                                [*params, limit, offset]).fetchall()
        return jsonify(items=[decode(r) for r in rows], total=total)

    @app.route('/api/library/<int:recipe_id>', methods=['GET', 'PATCH', 'DELETE'])
    @login_required
    def library_item(recipe_id):
        where, params = access()
        with get_db() as conn:
            row = conn.execute(f'SELECT * FROM saved_recipes WHERE id=? AND {where}',
                               [recipe_id, *params]).fetchone()
            if row is None:
                return jsonify(error='レシピが見つかりません'), 404
            if request.method == 'DELETE':
                conn.execute('UPDATE saved_recipes SET deleted_at=CURRENT_TIMESTAMP WHERE id=?', (recipe_id,))
                conn.commit()
                return jsonify(status='deleted')
            if request.method == 'PATCH':
                try:
                    recipe = apply_confirmed_recipe(json.loads(row['recipe_data']), request.get_json(silent=True))
                except (RecipeEditError, TypeError, ValueError):
                    return jsonify(error='レシピ名と材料または手順を確認してください'), 400
                conn.execute('''UPDATE saved_recipes SET name=?,recipe_data=?,updated_at=CURRENT_TIMESTAMP
                    WHERE id=?''', (recipe['name'], json.dumps(recipe, ensure_ascii=False), recipe_id))
                conn.commit()
                row = conn.execute('SELECT * FROM saved_recipes WHERE id=?', (recipe_id,)).fetchone()
            return jsonify(decode(row))
