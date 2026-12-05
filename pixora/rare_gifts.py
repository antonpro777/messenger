from datetime import datetime, timedelta

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError


def register_rare_gifts(app, db, User, Message, FonsTransaction, fons_balance):
    RARE_GIFTS = {
        "flash": {"name": "Flash", "emoji": "⚡🦊", "character": "🦊", "mood": "Молниеносный дух", "style": "flash"},
        "cybermesh": {"name": "CyberMesh", "emoji": "🕸️🤖", "character": "🤖", "mood": "Кибер-страж", "style": "cybermesh"},
        "super-map": {"name": "Super Map", "emoji": "🗺️🪄", "character": "🪄", "mood": "Магическая карта", "style": "supermap"},
        "flash-cap": {"name": "Flash Cap", "emoji": "🧢⚡", "character": "🧢", "mood": "Кепка скорости", "style": "flashcap"},
        "cash-sheet": {"name": "Cash Sheet", "emoji": "💸🦎", "character": "🦎", "mood": "Золотой хамелеон", "style": "cashsheet"},
        "flash-mash": {"name": "Flash Mash", "emoji": "⚡🍄", "character": "🍄", "mood": "Энергетический гриб", "style": "flashmash"},
        "pepe-mash": {"name": "Pepe Mash", "emoji": "🐸💚", "character": "🐸", "mood": "Неоновый лягушонок", "style": "pepemash"},
        "grind-flash": {"name": "Grind Flash", "emoji": "💎🛹", "character": "🛹", "mood": "Кристальный райдер", "style": "grindflash"},
        "flange-maple": {"name": "Flange Maple", "emoji": "🍁🦋", "character": "🦋", "mood": "Кленовый хранитель", "style": "flangemaple"},
        "meeple-map": {"name": "Meeple Map", "emoji": "🧩👾", "character": "👾", "mood": "Пиксельный исследователь", "style": "meeplemap"},
    }
    BACKGROUNDS = {
        "aurora": {"name": "Aurora Glass", "extra": 0, "style": "aurora"},
        "neon": {"name": "Neon Pulse", "extra": 250, "style": "neon"},
        "ocean": {"name": "Deep Ocean", "extra": 500, "style": "ocean"},
        "obsidian": {"name": "Obsidian", "extra": 1000, "style": "obsidian"},
        "prism": {"name": "Prism Holo", "extra": 2000, "style": "prism"},
    }

    class RareGiftClock(db.Model):
        __tablename__ = "rare_gift_clock"
        id = db.Column(db.Integer, primary_key=True)
        started_at = db.Column(db.DateTime, nullable=False)

    class RareGiftEdition(db.Model):
        __tablename__ = "rare_gift_edition"
        id = db.Column(db.Integer, primary_key=True)
        gift_key = db.Column(db.String(30), nullable=False, index=True)
        serial_number = db.Column(db.Integer, nullable=False)
        mint_slot = db.Column(db.DateTime, nullable=False)
        minted_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
        owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True, index=True)
        background_key = db.Column(db.String(24), nullable=True)
        purchase_price = db.Column(db.Integer, nullable=True)
        listed_price = db.Column(db.Integer, nullable=True, index=True)
        owner = db.relationship("User", foreign_keys=[owner_id])
        __table_args__ = (
            db.UniqueConstraint("gift_key", "serial_number", name="unique_rare_gift_serial"),
            db.UniqueConstraint("gift_key", "mint_slot", name="unique_rare_gift_mint_slot"),
        )

    class RareGiftTransfer(db.Model):
        __tablename__ = "rare_gift_transfer"
        id = db.Column(db.Integer, primary_key=True)
        edition_id = db.Column(db.Integer, db.ForeignKey("rare_gift_edition.id"), nullable=False, index=True)
        sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
        recipient_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
        price = db.Column(db.Integer, nullable=False)
        background_key = db.Column(db.String(24), nullable=False)
        created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
        edition = db.relationship("RareGiftEdition")
        sender = db.relationship("User", foreign_keys=[sender_id])
        recipient = db.relationship("User", foreign_keys=[recipient_id])

    def edition_price(edition, background_key):
        background = BACKGROUNDS.get(background_key)
        if not background:
            return 0
        if edition.serial_number == 1:
            age_days = max(0, (datetime.utcnow() - edition.minted_at).days)
            base = 20000 + min(age_days * 250, 30000)
        else:
            cheaper_steps = (edition.serial_number - 1) // 10 + 1
            base = max(500, 20000 - cheaper_steps * 1000)
        return base + background["extra"]

    def ensure_minted():
        clock = db.session.get(RareGiftClock, 1)
        if clock is None:
            clock = RareGiftClock(id=1, started_at=datetime.utcnow().replace(second=0, microsecond=0))
            db.session.add(clock)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
            return

        current_slot = datetime.utcnow().replace(second=0, microsecond=0)
        first_slot = clock.started_at.replace(second=0, microsecond=0) + timedelta(minutes=1)
        changed = False
        for gift_key in RARE_GIFTS:
            latest = db.session.query(func.max(RareGiftEdition.mint_slot)).filter_by(gift_key=gift_key).scalar()
            next_slot = max(first_slot, latest + timedelta(minutes=1)) if latest else first_slot
            while next_slot <= current_slot:
                last_serial = db.session.query(func.max(RareGiftEdition.serial_number)).filter_by(gift_key=gift_key).scalar() or 0
                db.session.add(RareGiftEdition(
                    gift_key=gift_key,
                    serial_number=last_serial + 1,
                    mint_slot=next_slot,
                    minted_at=next_slot,
                ))
                next_slot += timedelta(minutes=1)
                changed = True
        if changed:
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()

    def rare_gifts_for_user(user_id):
        return RareGiftEdition.query.filter_by(owner_id=user_id).order_by(RareGiftEdition.minted_at.desc()).all()

    @app.context_processor
    def inject_rare_gift_globals():
        def stock_count(gift_key):
            return RareGiftEdition.query.filter_by(gift_key=gift_key, owner_id=None).count()
        return {
            "rare_catalog": RARE_GIFTS,
            "rare_backgrounds": BACKGROUNDS,
            "rare_gifts_for_user": rare_gifts_for_user,
            "rare_stock_count": stock_count,
        }

    @app.route("/shop/rare")
    @login_required
    def rare_shop():
        ensure_minted()
        selected_key = request.args.get("gift", "")
        if selected_key not in RARE_GIFTS:
            selected_key = ""
        available_editions = []
        if selected_key:
            available_editions = RareGiftEdition.query.filter_by(gift_key=selected_key, owner_id=None).order_by(RareGiftEdition.serial_number.asc()).limit(100).all()
        inventory = RareGiftEdition.query.filter_by(owner_id=current_user.id).order_by(RareGiftEdition.minted_at.desc()).all()
        listings = RareGiftEdition.query.filter(RareGiftEdition.owner_id.isnot(None), RareGiftEdition.listed_price.isnot(None)).order_by(RareGiftEdition.listed_price.asc()).limit(100).all()
        return render_template(
            "rare_shop.html",
            selected_key=selected_key,
            available_editions=available_editions,
            inventory=inventory,
            listings=listings,
            balance=fons_balance(current_user.id),
            edition_price=edition_price,
        )

    @app.route("/shop/rare/buy", methods=["POST"])
    @login_required
    def buy_rare_gift():
        ensure_minted()
        edition_id = request.form.get("edition_id", type=int)
        background_key = request.form.get("background", "")
        recipient_name = request.form.get("recipient", "").strip().lower()
        edition = RareGiftEdition.query.filter_by(id=edition_id).with_for_update().first_or_404()
        if edition.owner_id is not None or background_key not in BACKGROUNDS:
            flash("Этот экземпляр уже недоступен. Обнови каталог.", "error")
            return redirect(url_for("rare_shop", gift=edition.gift_key))
        recipient = current_user if not recipient_name or recipient_name == current_user.username else User.query.filter_by(username=recipient_name).first()
        if recipient is None:
            flash("Пользователь с таким именем не найден.", "error")
            return redirect(url_for("rare_shop", gift=edition.gift_key))
        db.session.query(User.id).filter(User.id == current_user.id).with_for_update().first()
        price = edition_price(edition, background_key)
        if fons_balance(current_user.id) < price:
            flash("Не хватает фонов для этого коллекционного подарка.", "error")
            return redirect(url_for("rare_shop", gift=edition.gift_key))
        edition.owner_id = recipient.id
        edition.background_key = background_key
        edition.purchase_price = price
        edition.listed_price = None
        db.session.add(FonsTransaction(user_id=current_user.id, amount=-price, reason=f"RARE {RARE_GIFTS[edition.gift_key]['name']} #{edition.serial_number:04d}"))
        if recipient.id != current_user.id:
            background_name = BACKGROUNDS[background_key]["name"]
            gift_name = RARE_GIFTS[edition.gift_key]["name"]
            transfer = RareGiftTransfer(edition=edition, sender_id=current_user.id, recipient_id=recipient.id, price=price, background_key=background_key)
            db.session.add(transfer)
            db.session.add(Message(
                sender_id=current_user.id,
                recipient_id=recipient.id,
                body=f"🎁 @{current_user.username} подарил вам {gift_name} #{edition.serial_number:04d} · {background_name} · {price:,} фонов.".replace(",", " "),
            ))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Этот экземпляр уже купил другой пользователь. Выбери другой номер.", "error")
            return redirect(url_for("rare_shop", gift=edition.gift_key))
        flash(f"{RARE_GIFTS[edition.gift_key]['name']} #{edition.serial_number:04d} теперь принадлежит @{recipient.username}.", "success")
        return redirect(url_for("rare_shop", gift=edition.gift_key))

    @app.route("/shop/rare/list/<int:edition_id>", methods=["POST"])
    @login_required
    def list_rare_gift(edition_id):
        edition = RareGiftEdition.query.filter_by(id=edition_id, owner_id=current_user.id).first_or_404()
        try:
            asking_price = int(request.form.get("price", "0"))
        except (TypeError, ValueError):
            asking_price = 0
        if not 500 <= asking_price <= 100000:
            flash("Цена продажи должна быть от 500 до 100 000 фонов.", "error")
        else:
            edition.listed_price = asking_price
            db.session.commit()
            flash("Экземпляр выставлен на внутреннюю торговую площадку Pixora.", "success")
        return redirect(url_for("rare_shop") + "#inventory")

    @app.route("/shop/rare/unlist/<int:edition_id>", methods=["POST"])
    @login_required
    def unlist_rare_gift(edition_id):
        edition = RareGiftEdition.query.filter_by(id=edition_id, owner_id=current_user.id).first_or_404()
        edition.listed_price = None
        db.session.commit()
        flash("Объявление снято с продажи.", "success")
        return redirect(url_for("rare_shop") + "#inventory")

    @app.route("/shop/market/buy/<int:edition_id>", methods=["POST"])
    @login_required
    def buy_listed_rare_gift(edition_id):
        edition = RareGiftEdition.query.filter_by(id=edition_id).with_for_update().first_or_404()
        seller_id = edition.owner_id
        if seller_id is None or edition.listed_price is None or seller_id == current_user.id:
            flash("Этот экземпляр нельзя купить.", "error")
            return redirect(url_for("rare_shop") + "#market")
        price = int(edition.listed_price)
        db.session.query(User.id).filter(User.id.in_([current_user.id, seller_id])).order_by(User.id).with_for_update().all()
        if fons_balance(current_user.id) < price:
            flash("Не хватает фонов для покупки.", "error")
            return redirect(url_for("rare_shop") + "#market")
        seller = db.session.get(User, seller_id)
        edition.owner_id = current_user.id
        edition.listed_price = None
        db.session.add(FonsTransaction(user_id=current_user.id, amount=-price, reason=f"Покупка RARE #{edition.serial_number:04d}"))
        db.session.add(FonsTransaction(user_id=seller_id, amount=price, reason=f"Продажа RARE #{edition.serial_number:04d}"))
        background_name = BACKGROUNDS.get(edition.background_key, BACKGROUNDS["aurora"])["name"]
        gift_name = RARE_GIFTS[edition.gift_key]["name"]
        db.session.add(RareGiftTransfer(edition=edition, sender_id=seller_id, recipient_id=current_user.id, price=price, background_key=edition.background_key or "aurora"))
        db.session.add(Message(
            sender_id=seller_id,
            recipient_id=current_user.id,
            body=f"🛍️ Вы приобрели {gift_name} #{edition.serial_number:04d} у @{seller.username} · {background_name} · {price:,} фонов.".replace(",", " "),
        ))
        db.session.commit()
        flash(f"Вы купили {gift_name} #{edition.serial_number:04d}.", "success")
        return redirect(url_for("rare_shop") + "#inventory")
